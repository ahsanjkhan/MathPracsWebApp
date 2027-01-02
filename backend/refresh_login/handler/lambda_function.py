import base64
import hashlib
import hmac
import json
import os
import time
from typing import Dict, List, Optional, Union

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
        cookies = get_request_cookies(event)
        refresh_token = cookies.get(REFRESH_TOKEN_COOKIE_NAME)
        username = get_username_from_id_token(cookies.get(ID_TOKEN_COOKIE_NAME))
        if not refresh_token or not username:
            return build_response(HTTP_STATUS_UNAUTHORIZED, {RESPONSE_KEY_MESSAGE: MESSAGE_SESSION_EXPIRED}, build_expired_cookies())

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
            return build_response(HTTP_STATUS_UNAUTHORIZED, {RESPONSE_KEY_MESSAGE: MESSAGE_SESSION_EXPIRED}, build_expired_cookies())

        authentication_result = response[COGNITO_RESPONSE_KEY_AUTHENTICATION_RESULT]
        print("Login refreshed")
        return build_response(HTTP_STATUS_OK, {}, [
            build_cookie(ID_TOKEN_COOKIE_NAME, authentication_result[COGNITO_RESPONSE_KEY_ID_TOKEN], LOGIN_COOKIE_MAX_AGE_SECONDS),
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


def get_username_from_id_token(id_token: Optional[str]) -> Optional[str]:
    try:
        payload = id_token.split('.')[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
    except Exception:
        return None
    username = claims.get(CLAIM_KEY_COGNITO_USERNAME)
    return username if isinstance(username, str) and username.isdigit() else None


def get_client_secret() -> str:
    if cached_client_secret['value'] is None or time.monotonic() - cached_client_secret['fetched_at'] >= CLIENT_SECRET_CACHE_DURATION_SECONDS:
        response = secretsmanager_client.get_secret_value(SecretId=os.environ.get(ENV_USER_POOL_CLIENT_SECRET_ARN))
        cached_client_secret['value'] = json.loads(response['SecretString'])[SECRET_KEY_CLIENT_SECRET_VALUE]
        cached_client_secret['fetched_at'] = time.monotonic()
    return cached_client_secret['value']


def compute_secret_hash(client_secret: str, user_pool_client_id: str, username: str) -> str:
    digest = hmac.new(client_secret.encode(), (username + user_pool_client_id).encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()
