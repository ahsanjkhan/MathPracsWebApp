import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Union
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception

import boto3
import httpx
import phonenumbers
from aws_lambda_typing import context as lambda_context
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

from .constants import *

METRICS_NAMESPACE = "MathPracs/WebApp"
FAILURES_METRIC_NAME = "Failures"
LOGIN_SECURITY_METRIC_NAME = "LoginSecurity"
cloudwatch_client = boto3.client('cloudwatch')
dynamodb = boto3.resource(AWS_SERVICE_DYNAMODB)
secretsmanager_client = boto3.client(AWS_SERVICE_SECRETSMANAGER)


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

        turnstile_secrets = get_secrets(os.environ.get(ENV_TURNSTILE_CREDENTIALS_SECRET_NAME))

        try:
            turnstile_result = verify_turnstile_token(turnstile_secrets[SECRET_KEY_TURNSTILE_SECRET_KEY], body.get(BODY_KEY_TURNSTILE_TOKEN) or '')
        except Exception as e:
            print(f"Failed to verify Turnstile token: {e}")
            emit_metric("APIFailure", "TurnstileSiteverifyFailed")
            raise

        if not turnstile_result.get(TURNSTILE_RESPONSE_KEY_SUCCESS):
            print(f"Turnstile check failed: {turnstile_result.get(TURNSTILE_RESPONSE_KEY_ERROR_CODES)}")
            emit_metric("LoginSecurity", "TurnstileRejected")
            return build_response(HTTP_STATUS_FORBIDDEN, MESSAGE_SECURITY_CHECK_FAILED)

        parsed_phone_number = parse_phone_number(body.get(BODY_KEY_PHONE_NUMBER))
        if not parsed_phone_number:
            return build_response(HTTP_STATUS_BAD_REQUEST, MESSAGE_INVALID_PHONE_NUMBER)

        e164_phone_number = phonenumbers.format_number(parsed_phone_number, phonenumbers.PhoneNumberFormat.E164)
        ddb_phone_number = e164_phone_number.lstrip('+')

        students_metadata_table = dynamodb.Table(os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME))

        try:
            students_metadata = scan_all_items_from_db(students_metadata_table)
        except Exception as e:
            print(f"Failed to scan students metadata table: {e}")
            emit_metric("StudentInfoDDB", "MetadataScanException")
            raise

        if not any(ddb_phone_number in student.get(DYNAMODB_KEY_PHONE_NUMBERS, {}) for student in students_metadata):
            print("Login code requested for an unregistered number")
            return build_response(HTTP_STATUS_NOT_FOUND, MESSAGE_NOT_REGISTERED)

        login_attempts_table = dynamodb.Table(os.environ.get(ENV_LOGIN_ATTEMPTS_TABLE_NAME))

        try:
            locked = is_phone_number_locked(login_attempts_table, ddb_phone_number)
        except Exception as e:
            print(f"Failed to read login attempts: {e}")
            emit_metric("LoginAttemptsDDB", "GetLoginAttemptsException")
            raise

        if locked:
            print("Login code requested for a locked number")
            return build_response(HTTP_STATUS_FORBIDDEN, MESSAGE_UNABLE_TO_LOG_IN)

        secrets = get_secrets(os.environ.get(ENV_TWILIO_CREDENTIALS_SECRET_NAME))
        twilio_client = Client(secrets[SECRET_KEY_TWILIO_API_KEY_SID], secrets[SECRET_KEY_TWILIO_API_KEY_SECRET], secrets[SECRET_KEY_TWILIO_ACCOUNT_SID])

        try:
            send_verification_code(twilio_client, os.environ.get(ENV_VERIFY_SERVICE_SID), os.environ.get(ENV_VERIFY_RATE_LIMIT_UNIQUE_NAME), e164_phone_number)
        except TwilioRestException as e:
            if e.code in (TWILIO_ERROR_CODE_MAX_SEND_ATTEMPTS, TWILIO_ERROR_CODE_TOO_MANY_REQUESTS):
                print(f"Twilio Verify send limit reached (status {e.status}, code {e.code}): {e.msg}")
                return build_response(HTTP_STATUS_TOO_MANY_REQUESTS, MESSAGE_LIMIT_EXCEEDED)
            print(f"Failed to send verification code (status {e.status}, code {e.code}): {e.msg}")
            emit_metric("APIFailure", "TwilioVerificationSendFailed")
            raise

        try:
            record_code_sent(login_attempts_table, ddb_phone_number)
        except Exception as e:
            print(f"Failed to record that a login code was sent: {e}")
            emit_metric("LoginAttemptsDDB", "RecordCodeSentException")
            raise

        print("Login code sent")
        display_phone_number = phonenumbers.format_number(parsed_phone_number, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
        return build_response(HTTP_STATUS_OK, MESSAGE_CODE_SENT.format(phone_number=display_phone_number))

    except Exception as e:
        print(f"Error: {str(e)}")
        emit_metric("UnknownFailures", "UnhandledException")
        return build_response(HTTP_STATUS_SERVER_ERROR, MESSAGE_UNKNOWN_ERROR)


def build_response(status_code: int, message: str) -> Dict[str, Union[str, int, Dict[str, str]]]:
    return {
        'statusCode': status_code,
        'headers': {'Content-Type': 'application/json'},
        'body': json.dumps({RESPONSE_KEY_MESSAGE: message})
    }


def parse_phone_number(phone_number: Optional[str]) -> Optional[phonenumbers.PhoneNumber]:
    try:
        parsed_phone_number = phonenumbers.parse(phone_number or '', None)
    except phonenumbers.NumberParseException:
        return None
    return parsed_phone_number if phonenumbers.is_valid_number(parsed_phone_number) else None


def get_secrets(secret_name: str) -> Dict[str, str]:
    response = secretsmanager_client.get_secret_value(SecretId=secret_name)
    return json.loads(response['SecretString'])


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10), retry=retry_if_exception(lambda e: isinstance(e, httpx.HTTPError)), reraise=True)
def verify_turnstile_token(secret_key: str, token: str) -> Dict[str, Union[bool, List[str]]]:
    response = httpx.post(
        TURNSTILE_SITEVERIFY_URL,
        data={"secret": secret_key, "response": token},
        timeout=TURNSTILE_SITEVERIFY_TIMEOUT_SECONDS
    )
    response.raise_for_status()
    return response.json()


def is_transient_twilio_error(e: Exception) -> bool:
    if not isinstance(e, TwilioRestException):
        return False
    return e.status == HTTP_STATUS_SERVICE_UNAVAILABLE


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10), retry=retry_if_exception(is_transient_twilio_error), reraise=True)
def send_verification_code(twilio_client: Client, verify_service_sid: str, rate_limit_unique_name: str, phone_number: str) -> None:
    twilio_client.verify.v2.services(verify_service_sid).verifications.create(
        to=phone_number,
        channel=TWILIO_CHANNEL_SMS,
        rate_limits={rate_limit_unique_name: phone_number}
    )


def is_phone_number_locked(login_attempts_table, phone_number: str) -> bool:
    item = login_attempts_table.get_item(Key={DYNAMODB_KEY_PHONE_NUMBER: phone_number}).get('Item', {})
    if int(item.get(DYNAMODB_KEY_FAILED_ATTEMPTS, 0)) < MAX_FAILED_LOGIN_ATTEMPTS:
        return False
    if is_lock_active(item.get(DYNAMODB_KEY_LOCKED_AT)):
        return True
    login_attempts_table.delete_item(Key={DYNAMODB_KEY_PHONE_NUMBER: phone_number})
    print("Cleared an expired lock")
    return False


def is_lock_active(locked_at: Optional[str]) -> bool:
    if locked_at is None:
        return True
    try:
        locked_time = datetime.fromisoformat(locked_at)
    except (TypeError, ValueError):
        return True
    return datetime.now(timezone.utc) - locked_time < timedelta(seconds=LOCK_DURATION_SECONDS)


def record_code_sent(login_attempts_table, phone_number: str) -> None:
    now = int(time.time())
    login_attempts_table.update_item(
        Key={DYNAMODB_KEY_PHONE_NUMBER: phone_number},
        UpdateExpression=f'SET {DYNAMODB_KEY_CODE_SENT_AT} = :now, {DYNAMODB_KEY_EXPIRES_AT} = :expires_at',
        ExpressionAttributeValues={':now': now, ':expires_at': now + LOCK_DURATION_SECONDS}
    )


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
        get_secrets(os.environ.get(ENV_TURNSTILE_CREDENTIALS_SECRET_NAME))
        secrets = get_secrets(os.environ.get(ENV_TWILIO_CREDENTIALS_SECRET_NAME))
        twilio_client = Client(secrets[SECRET_KEY_TWILIO_API_KEY_SID], secrets[SECRET_KEY_TWILIO_API_KEY_SECRET], secrets[SECRET_KEY_TWILIO_ACCOUNT_SID])
        twilio_client.verify.v2.services(os.environ.get(ENV_VERIFY_SERVICE_SID)).verifications
        dynamodb.Table(os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME)).scan(Limit=1)
    except Exception as e:
        print(f"Warm-up failed: {e}")
