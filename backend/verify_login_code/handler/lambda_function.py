import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Union

import boto3
import phonenumbers
from aws_lambda_typing import context as lambda_context
from botocore.exceptions import ClientError

from .constants import *

METRICS_NAMESPACE = "MathPracs/WebApp"
FAILURES_METRIC_NAME = "Failures"
LOGIN_SECURITY_METRIC_NAME = "LoginSecurity"
cloudwatch_client = boto3.client('cloudwatch')
secretsmanager_client = boto3.client(AWS_SERVICE_SECRETSMANAGER)
dynamodb = boto3.resource(AWS_SERVICE_DYNAMODB)
cognito_client = boto3.client(AWS_SERVICE_COGNITO_IDP)
cached_client_secret = {'value': None, 'fetched_at': 0.0}


def emit_metric(metric_name: str, reason: str) -> None:
    try:
        metric_data = [{
            'MetricName': metric_name,
            'Dimensions': [{'Name': 'Reason', 'Value': reason}],
            'Value': 1,
            'Unit': 'Count'
        }]
        if metric_name != LOGIN_SECURITY_METRIC_NAME:
            metric_data.append({
                'MetricName': FAILURES_METRIC_NAME,
                'Dimensions': [{'Name': 'FunctionName', 'Value': os.environ['AWS_LAMBDA_FUNCTION_NAME']}],
                'Value': 1,
                'Unit': 'Count'
            })
        cloudwatch_client.put_metric_data(Namespace=METRICS_NAMESPACE, MetricData=metric_data)
    except Exception as e:
        print(f"Failed to emit metric {metric_name}/{reason}: {e}")


def lambda_handler(event: Dict[str, Union[str, int, float, bool, None]], context: lambda_context.Context) -> Dict[str, Union[str, int, Dict[str, str]]]:
    try:
        if event.get(EVENT_KEY_WARMUP):
            warm_up()
            return {}

        body = json.loads(event.get(EVENT_KEY_BODY) or '{}')
        parsed_phone_number = parse_phone_number(body.get(BODY_KEY_PHONE_NUMBER))
        if not parsed_phone_number:
            return build_response(HTTP_STATUS_BAD_REQUEST, {RESPONSE_KEY_MESSAGE: MESSAGE_INVALID_PHONE_NUMBER})

        code = str(body.get(BODY_KEY_CODE) or '')
        if not code:
            return build_response(HTTP_STATUS_UNAUTHORIZED, {RESPONSE_KEY_MESSAGE: MESSAGE_CODE_DID_NOT_WORK})

        username = phonenumbers.format_number(parsed_phone_number, phonenumbers.PhoneNumberFormat.E164).lstrip('+')

        students_metadata_table = dynamodb.Table(os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME))

        try:
            students_metadata = scan_all_items_from_db(students_metadata_table)
        except Exception as e:
            print(f"Failed to scan students metadata table: {e}")
            emit_metric("StudentInfoDDB", "MetadataScanException")
            raise

        if not any(username in student.get(DYNAMODB_KEY_PHONE_NUMBERS, {}) for student in students_metadata):
            print("Login code verification attempted for an unregistered number")
            return build_response(HTTP_STATUS_UNAUTHORIZED, {RESPONSE_KEY_MESSAGE: MESSAGE_CODE_DID_NOT_WORK})

        login_attempts_table = dynamodb.Table(os.environ.get(ENV_LOGIN_ATTEMPTS_TABLE_NAME))

        try:
            code_pending = has_recent_code(login_attempts_table, username)
        except Exception as e:
            print(f"Failed to read login attempts: {e}")
            emit_metric("LoginAttemptsDDB", "GetLoginAttemptsException")
            raise

        if not code_pending:
            print("Login code verification attempted with no recent code sent")
            return build_response(HTTP_STATUS_UNAUTHORIZED, {RESPONSE_KEY_MESSAGE: MESSAGE_CODE_DID_NOT_WORK})

        try:
            failed_attempts = reserve_login_attempt(login_attempts_table, username)
        except ClientError as e:
            if e.response['Error']['Code'] == DYNAMODB_ERROR_CONDITIONAL_CHECK_FAILED:
                print("Login code verification attempted for a locked number")
                return build_response(HTTP_STATUS_FORBIDDEN, {RESPONSE_KEY_MESSAGE: MESSAGE_UNABLE_TO_LOG_IN})
            print(f"Failed to reserve login attempt: {e}")
            emit_metric("LoginAttemptsDDB", "ReserveLoginAttemptException")
            raise

        user_pool_id = os.environ.get(ENV_USER_POOL_ID)
        user_pool_client_id = os.environ.get(ENV_USER_POOL_CLIENT_ID)

        try:
            try:
                ensure_cognito_user_exists(cognito_client, user_pool_id, username)
            except Exception as e:
                print(f"Failed to create Cognito user: {e}")
                emit_metric("CognitoFailure", "CreateUserFailed")
                raise

            client_secret = get_client_secret()
            secret_hash = compute_secret_hash(client_secret, user_pool_client_id, username)

            try:
                authentication_result = log_in_with_code(cognito_client, user_pool_id, user_pool_client_id, username, secret_hash, code)
            except cognito_client.exceptions.NotAuthorizedException:
                authentication_result = None
            except cognito_client.exceptions.UserLambdaValidationException as e:
                print(f"Cognito auth challenge trigger failed: {e}")
                emit_metric("CognitoFailure", "AuthChallengeTriggerFailed")
                raise
        except Exception:
            release_login_attempt(login_attempts_table, username)
            raise

        if not authentication_result:
            emit_metric("LoginSecurity", "CodeRejected")
            if failed_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
                lock_phone_number(login_attempts_table, username)
                print("Phone number locked after too many incorrect codes")
                emit_metric("LoginSecurity", "NumberLocked")
                return build_response(HTTP_STATUS_FORBIDDEN, {RESPONSE_KEY_MESSAGE: MESSAGE_UNABLE_TO_LOG_IN})
            print("Login code rejected")
            return build_response(HTTP_STATUS_UNAUTHORIZED, {RESPONSE_KEY_MESSAGE: MESSAGE_CODE_DID_NOT_WORK})

        try:
            reset_login_attempts(login_attempts_table, username)
        except Exception as e:
            print(f"Failed to reset login attempts: {e}")
            emit_metric("LoginAttemptsDDB", "ResetLoginAttemptsException")

        print("Login code approved")
        return build_response(HTTP_STATUS_OK, {}, [
            build_cookie(ID_TOKEN_COOKIE_NAME, authentication_result[COGNITO_RESPONSE_KEY_ID_TOKEN], LOGIN_COOKIE_MAX_AGE_SECONDS),
            build_cookie(REFRESH_TOKEN_COOKIE_NAME, authentication_result[COGNITO_RESPONSE_KEY_REFRESH_TOKEN], LOGIN_COOKIE_MAX_AGE_SECONDS),
        ])

    except Exception as e:
        print(f"Error: {str(e)}")
        emit_metric("UnknownFailures", "UnhandledException")
        return build_response(HTTP_STATUS_SERVER_ERROR, {RESPONSE_KEY_MESSAGE: MESSAGE_UNKNOWN_ERROR})


def build_response(status_code: int, body: Dict[str, Union[str, int]], cookies: Optional[List[str]] = None) -> Dict[str, Union[str, int, Dict[str, str], Dict[str, List[str]]]]:
    response = {
        'statusCode': status_code,
        'headers': {'Content-Type': 'application/json'},
        'body': json.dumps(body)
    }
    if cookies:
        response['multiValueHeaders'] = {'Set-Cookie': cookies}
    return response


def build_cookie(name: str, value: str, max_age_seconds: int) -> str:
    return f'{name}={value}; Max-Age={max_age_seconds}; {COOKIE_ATTRIBUTES}'


def parse_phone_number(phone_number: Optional[str]) -> Optional[phonenumbers.PhoneNumber]:
    try:
        parsed_phone_number = phonenumbers.parse(phone_number or '', None)
    except phonenumbers.NumberParseException:
        return None
    return parsed_phone_number if phonenumbers.is_valid_number(parsed_phone_number) else None


def ensure_cognito_user_exists(cognito_client, user_pool_id: str, username: str) -> None:
    try:
        cognito_client.admin_get_user(UserPoolId=user_pool_id, Username=username)
        return
    except cognito_client.exceptions.UserNotFoundException:
        pass

    cognito_client.admin_create_user(
        UserPoolId=user_pool_id,
        Username=username,
        MessageAction=COGNITO_MESSAGE_ACTION_SUPPRESS
    )
    cognito_client.admin_set_user_password(
        UserPoolId=user_pool_id,
        Username=username,
        Password=secrets.token_urlsafe(UNUSED_PASSWORD_RANDOM_BYTES) + UNUSED_PASSWORD_COMPLEXITY_SUFFIX,
        Permanent=True
    )
    print("Created Cognito user")


def get_client_secret() -> str:
    if cached_client_secret['value'] is None or time.monotonic() - cached_client_secret['fetched_at'] >= CLIENT_SECRET_CACHE_DURATION_SECONDS:
        response = secretsmanager_client.get_secret_value(SecretId=os.environ.get(ENV_USER_POOL_CLIENT_SECRET_ARN))
        cached_client_secret['value'] = json.loads(response['SecretString'])[SECRET_KEY_CLIENT_SECRET_VALUE]
        cached_client_secret['fetched_at'] = time.monotonic()
    return cached_client_secret['value']


def compute_secret_hash(client_secret: str, user_pool_client_id: str, username: str) -> str:
    digest = hmac.new(client_secret.encode(), (username + user_pool_client_id).encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def log_in_with_code(cognito_client, user_pool_id: str, user_pool_client_id: str, username: str, secret_hash: str, code: str) -> Optional[Dict[str, Union[str, int]]]:
    initiate_response = cognito_client.admin_initiate_auth(
        UserPoolId=user_pool_id,
        ClientId=user_pool_client_id,
        AuthFlow=COGNITO_AUTH_FLOW_CUSTOM,
        AuthParameters={
            COGNITO_AUTH_PARAMETER_USERNAME: username,
            COGNITO_AUTH_PARAMETER_SECRET_HASH: secret_hash
        }
    )
    challenge_response = cognito_client.admin_respond_to_auth_challenge(
        UserPoolId=user_pool_id,
        ClientId=user_pool_client_id,
        ChallengeName=COGNITO_CHALLENGE_NAME_CUSTOM,
        Session=initiate_response[COGNITO_RESPONSE_KEY_SESSION],
        ChallengeResponses={
            COGNITO_AUTH_PARAMETER_USERNAME: username,
            COGNITO_CHALLENGE_RESPONSE_ANSWER: code,
            COGNITO_AUTH_PARAMETER_SECRET_HASH: secret_hash
        }
    )
    return challenge_response.get(COGNITO_RESPONSE_KEY_AUTHENTICATION_RESULT)


def reserve_login_attempt(login_attempts_table, phone_number: str) -> int:
    response = login_attempts_table.update_item(
        Key={DYNAMODB_KEY_PHONE_NUMBER: phone_number},
        UpdateExpression=f'ADD {DYNAMODB_KEY_FAILED_ATTEMPTS} :one SET {DYNAMODB_KEY_EXPIRES_AT} = :expires_at',
        ConditionExpression=f'attribute_not_exists({DYNAMODB_KEY_FAILED_ATTEMPTS}) OR {DYNAMODB_KEY_FAILED_ATTEMPTS} < :max',
        ExpressionAttributeValues={':one': 1, ':max': MAX_FAILED_LOGIN_ATTEMPTS, ':expires_at': int(time.time()) + LOCK_DURATION_SECONDS},
        ReturnValues='UPDATED_NEW'
    )
    return int(response['Attributes'][DYNAMODB_KEY_FAILED_ATTEMPTS])


def release_login_attempt(login_attempts_table, phone_number: str) -> None:
    login_attempts_table.update_item(
        Key={DYNAMODB_KEY_PHONE_NUMBER: phone_number},
        UpdateExpression=f'ADD {DYNAMODB_KEY_FAILED_ATTEMPTS} :minus_one',
        ExpressionAttributeValues={':minus_one': -1}
    )


def lock_phone_number(login_attempts_table, phone_number: str) -> None:
    login_attempts_table.update_item(
        Key={DYNAMODB_KEY_PHONE_NUMBER: phone_number},
        UpdateExpression=f'SET {DYNAMODB_KEY_LOCKED_AT} = if_not_exists({DYNAMODB_KEY_LOCKED_AT}, :now), {DYNAMODB_KEY_EXPIRES_AT} = :expires_at',
        ExpressionAttributeValues={':now': datetime.now(timezone.utc).isoformat(), ':expires_at': int(time.time()) + LOCK_DURATION_SECONDS}
    )


def has_recent_code(login_attempts_table, phone_number: str) -> bool:
    item = login_attempts_table.get_item(Key={DYNAMODB_KEY_PHONE_NUMBER: phone_number}).get('Item', {})
    code_sent_at = item.get(DYNAMODB_KEY_CODE_SENT_AT)
    return code_sent_at is not None and time.time() - int(code_sent_at) <= CODE_VALIDITY_SECONDS


def reset_login_attempts(login_attempts_table, phone_number: str) -> None:
    login_attempts_table.delete_item(Key={DYNAMODB_KEY_PHONE_NUMBER: phone_number})


def scan_all_items_from_db(table) -> List[Dict]:
    db_items = []
    response = table.scan()
    db_items.extend(response.get('Items', []))

    while 'LastEvaluatedKey' in response:
        response = table.scan(ExclusiveStartKey=response['LastEvaluatedKey'])
        db_items.extend(response.get('Items', []))

    return db_items


def warm_up() -> None:
    try:
        get_client_secret()
        dynamodb.Table(os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME)).scan(Limit=1)
        try:
            cognito_client.admin_get_user(UserPoolId=os.environ.get(ENV_USER_POOL_ID), Username=WARMUP_USERNAME)
        except cognito_client.exceptions.UserNotFoundException:
            pass
    except Exception as e:
        print(f"Warm-up failed: {e}")
