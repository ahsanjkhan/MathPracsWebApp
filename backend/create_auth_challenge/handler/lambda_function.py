from typing import Dict, Union

import boto3
from aws_lambda_typing import context as lambda_context

from .constants import *

METRICS_NAMESPACE = "MathPracs/WebApp"
cloudwatch_client = boto3.client('cloudwatch')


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


def lambda_handler(event: Dict[str, Union[str, int, float, bool, None]], context: lambda_context.Context) -> Dict[str, Union[str, int, float, bool, None]]:
    try:
        event[EVENT_KEY_RESPONSE][RESPONSE_KEY_PUBLIC_CHALLENGE_PARAMETERS] = {CHALLENGE_PARAMETER_KEY_CHANNEL: CHALLENGE_CHANNEL_SMS}
        event[EVENT_KEY_RESPONSE][RESPONSE_KEY_PRIVATE_CHALLENGE_PARAMETERS] = {CHALLENGE_PARAMETER_KEY_CHANNEL: CHALLENGE_CHANNEL_SMS}
        event[EVENT_KEY_RESPONSE][RESPONSE_KEY_CHALLENGE_METADATA] = CHALLENGE_METADATA_SMS_CODE
        return event

    except Exception as e:
        print(f"Error: {str(e)}")
        emit_metric("UnknownFailures", "UnhandledException")
        raise
