import json
import os
import time
from typing import Dict, Union

import boto3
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
        refresh_token = body.get(BODY_KEY_REFRESH_TOKEN)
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


def build_response(status_code: int, message: str) -> Dict[str, Union[str, int, Dict[str, str]]]:
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': os.environ.get(ENV_ALLOWED_ORIGIN)
        },
        'body': json.dumps({RESPONSE_KEY_MESSAGE: message})
    }


def get_client_secret() -> str:
    if cached_client_secret['value'] is None or time.monotonic() - cached_client_secret['fetched_at'] >= CLIENT_SECRET_CACHE_DURATION_SECONDS:
        response = secretsmanager_client.get_secret_value(SecretId=os.environ.get(ENV_USER_POOL_CLIENT_SECRET_ARN))
        cached_client_secret['value'] = json.loads(response['SecretString'])[SECRET_KEY_CLIENT_SECRET_VALUE]
        cached_client_secret['fetched_at'] = time.monotonic()
    return cached_client_secret['value']
