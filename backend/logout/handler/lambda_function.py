import json
import os
import time
from typing import Dict, List, Union

import boto3
from aws_lambda_typing import context as lambda_context

from .constants import *

METRICS_NAMESPACE = "MathPracs/WebApp"
FAILURES_METRIC_NAME = "Failures"
cloudwatch_client = boto3.client('cloudwatch')
secretsmanager_client = boto3.client(AWS_SERVICE_SECRETSMANAGER)
cached_client_secret = {'value': None, 'fetched_at': 0.0}


def emit_metric(metric_name: str, reason: str) -> None:
    try:
        cloudwatch_client.put_metric_data(
            Namespace=METRICS_NAMESPACE,
            MetricData=[
                {
                    'MetricName': metric_name,
                    'Dimensions': [{'Name': 'Reason', 'Value': reason}],
                    'Value': 1,
                    'Unit': 'Count'
                },
                {
                    'MetricName': FAILURES_METRIC_NAME,
                    'Dimensions': [{'Name': 'FunctionName', 'Value': os.environ['AWS_LAMBDA_FUNCTION_NAME']}],
                    'Value': 1,
                    'Unit': 'Count'
                }
            ]
        )
    except Exception as e:
        print(f"Failed to emit metric {metric_name}/{reason}: {e}")


def lambda_handler(event: Dict[str, Union[str, int, float, bool, None]], context: lambda_context.Context) -> Dict[str, Union[str, int, Dict[str, str], Dict[str, List[str]]]]:
    try:
        refresh_token = get_request_cookies(event).get(REFRESH_TOKEN_COOKIE_NAME)
        if not refresh_token:
            return build_response(HTTP_STATUS_OK, MESSAGE_LOGGED_OUT)

        user_pool_client_id = os.environ.get(ENV_USER_POOL_CLIENT_ID)
        cognito_client = boto3.client(AWS_SERVICE_COGNITO_IDP)

        client_secret = get_client_secret()

        try:
            cognito_client.revoke_token(Token=refresh_token, ClientId=user_pool_client_id, ClientSecret=client_secret)
            print("Refresh token revoked")
        except cognito_client.exceptions.UnauthorizedException as e:
            print(f"Refresh token was not valid for revocation: {e}")

        return build_response(HTTP_STATUS_OK, MESSAGE_LOGGED_OUT)

    except Exception as e:
        print(f"Error: {str(e)}")
        emit_metric("UnknownFailures", "UnhandledException")
        return build_response(HTTP_STATUS_SERVER_ERROR, MESSAGE_UNKNOWN_ERROR)


def build_response(status_code: int, message: str) -> Dict[str, Union[str, int, Dict[str, str], Dict[str, List[str]]]]:
    return {
        'statusCode': status_code,
        'headers': {'Content-Type': 'application/json'},
        'multiValueHeaders': {'Set-Cookie': build_expired_cookies()},
        'body': json.dumps({RESPONSE_KEY_MESSAGE: message})
    }


def build_cookie(name: str, value: str, max_age_seconds: int) -> str:
    return f'{name}={value}; Max-Age={max_age_seconds}; {COOKIE_ATTRIBUTES}'


def build_expired_cookies() -> List[str]:
    return [build_cookie(ID_TOKEN_COOKIE_NAME, '', 0), build_cookie(REFRESH_TOKEN_COOKIE_NAME, '', 0)]


def get_request_cookies(event: Dict) -> Dict[str, str]:
    headers = event.get(EVENT_KEY_HEADERS) or {}
    cookie_header = next((value for name, value in headers.items() if name.lower() == HEADER_COOKIE), '') or ''
    cookies = {}
    for cookie in cookie_header.split(';'):
        name, separator, value = cookie.strip().partition('=')
        if separator:
            cookies[name] = value
    return cookies


def get_client_secret() -> str:
    if cached_client_secret['value'] is None or time.monotonic() - cached_client_secret['fetched_at'] >= CLIENT_SECRET_CACHE_DURATION_SECONDS:
        response = secretsmanager_client.get_secret_value(SecretId=os.environ.get(ENV_USER_POOL_CLIENT_SECRET_ARN))
        cached_client_secret['value'] = json.loads(response['SecretString'])[SECRET_KEY_CLIENT_SECRET_VALUE]
        cached_client_secret['fetched_at'] = time.monotonic()
    return cached_client_secret['value']
