import base64
import hashlib
import hmac
import json
import os
import time
from typing import Dict, Optional, Union

import boto3
import phonenumbers
from aws_lambda_typing import context as lambda_context

from .constants import *

METRICS_NAMESPACE = "MathPracs/WebApp"
cloudwatch_client = boto3.client('cloudwatch')
secretsmanager_client = boto3.client(AWS_SERVICE_SECRETSMANAGER)
cached_client_secret = {'value': None, 'fetched_at': 0.0}


def emit_metric(metric_name: str, reason: str) -> None:
    try:
        cloudwatch_client.put_metric_data(
            Namespace=METRICS_NAMESPACE,
            MetricData=[{
                'MetricName': metric_name,
                'Dimensions': [{'Name': 'Reason', 'Value': reason}],
                'Value': 1,
                'Unit': 'Count'
            }]
        )
    except Exception as e:
        print(f"Failed to emit metric {metric_name}/{reason}: {e}")


def lambda_handler(event: Dict[str, Union[str, int, float, bool, None]], context: lambda_context.Context) -> Dict[str, Union[str, int, Dict[str, str]]]:
    try:
        body = json.loads(event.get(EVENT_KEY_BODY) or '{}')
        parsed_phone_number = parse_phone_number(body.get(BODY_KEY_PHONE_NUMBER))
        refresh_token = body.get(BODY_KEY_REFRESH_TOKEN)
        if not parsed_phone_number or not refresh_token:
            return build_response(HTTP_STATUS_UNAUTHORIZED, {RESPONSE_KEY_MESSAGE: MESSAGE_SESSION_EXPIRED})

        username = phonenumbers.format_number(parsed_phone_number, phonenumbers.PhoneNumberFormat.E164).lstrip('+')
        user_pool_id = os.environ.get(ENV_USER_POOL_ID)
        user_pool_client_id = os.environ.get(ENV_USER_POOL_CLIENT_ID)
        cognito_client = boto3.client(AWS_SERVICE_COGNITO_IDP)

        client_secret = get_client_secret()

        try:
            response = cognito_client.admin_initiate_auth(
                UserPoolId=user_pool_id,
                ClientId=user_pool_client_id,
                AuthFlow=COGNITO_AUTH_FLOW_REFRESH_TOKEN,
                AuthParameters={
                    COGNITO_AUTH_PARAMETER_REFRESH_TOKEN: refresh_token,
                    COGNITO_AUTH_PARAMETER_SECRET_HASH: compute_secret_hash(client_secret, user_pool_client_id, username)
                }
            )
        except cognito_client.exceptions.NotAuthorizedException as e:
            print(f"Refresh token rejected: {e}")
            return build_response(HTTP_STATUS_UNAUTHORIZED, {RESPONSE_KEY_MESSAGE: MESSAGE_SESSION_EXPIRED})

        authentication_result = response[COGNITO_RESPONSE_KEY_AUTHENTICATION_RESULT]
        print("Login refreshed")
        return build_response(HTTP_STATUS_OK, {
            RESPONSE_KEY_ID_TOKEN: authentication_result[COGNITO_RESPONSE_KEY_ID_TOKEN],
            RESPONSE_KEY_ACCESS_TOKEN: authentication_result[COGNITO_RESPONSE_KEY_ACCESS_TOKEN],
            RESPONSE_KEY_EXPIRES_IN: authentication_result[COGNITO_RESPONSE_KEY_EXPIRES_IN]
        })

    except Exception as e:
        print(f"Error: {str(e)}")
        emit_metric("UnknownFailures", "UnhandledException")
        return build_response(HTTP_STATUS_SERVER_ERROR, {RESPONSE_KEY_MESSAGE: MESSAGE_UNKNOWN_ERROR})


def build_response(status_code: int, body: Dict[str, Union[str, int]]) -> Dict[str, Union[str, int, Dict[str, str]]]:
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': os.environ.get(ENV_ALLOWED_ORIGIN)
        },
        'body': json.dumps(body)
    }


def parse_phone_number(phone_number: Optional[str]) -> Optional[phonenumbers.PhoneNumber]:
    try:
        parsed_phone_number = phonenumbers.parse(phone_number or '', None)
    except phonenumbers.NumberParseException:
        return None
    return parsed_phone_number if phonenumbers.is_valid_number(parsed_phone_number) else None


def get_client_secret() -> str:
    if cached_client_secret['value'] is None or time.monotonic() - cached_client_secret['fetched_at'] >= CLIENT_SECRET_CACHE_DURATION_SECONDS:
        response = secretsmanager_client.get_secret_value(SecretId=os.environ.get(ENV_USER_POOL_CLIENT_SECRET_ARN))
        cached_client_secret['value'] = json.loads(response['SecretString'])[SECRET_KEY_CLIENT_SECRET_VALUE]
        cached_client_secret['fetched_at'] = time.monotonic()
    return cached_client_secret['value']


def compute_secret_hash(client_secret: str, user_pool_client_id: str, username: str) -> str:
    digest = hmac.new(client_secret.encode(), (username + user_pool_client_id).encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()
