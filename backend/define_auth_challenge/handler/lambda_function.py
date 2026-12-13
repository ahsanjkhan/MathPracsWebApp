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
        session = event[EVENT_KEY_REQUEST][REQUEST_KEY_SESSION]
        response = event[EVENT_KEY_RESPONSE]
        print(f"Defining next step after {len(session)} challenge(s)")

        if any(challenge[SESSION_KEY_CHALLENGE_NAME] != CHALLENGE_NAME_CUSTOM for challenge in session):
            response[RESPONSE_KEY_ISSUE_TOKENS] = False
            response[RESPONSE_KEY_FAIL_AUTHENTICATION] = True
        elif session and session[-1][SESSION_KEY_CHALLENGE_RESULT]:
            response[RESPONSE_KEY_ISSUE_TOKENS] = True
            response[RESPONSE_KEY_FAIL_AUTHENTICATION] = False
        elif len(session) >= MAX_CODE_ATTEMPTS:
            response[RESPONSE_KEY_ISSUE_TOKENS] = False
            response[RESPONSE_KEY_FAIL_AUTHENTICATION] = True
        else:
            response[RESPONSE_KEY_ISSUE_TOKENS] = False
            response[RESPONSE_KEY_FAIL_AUTHENTICATION] = False
            response[RESPONSE_KEY_CHALLENGE_NAME] = CHALLENGE_NAME_CUSTOM

        return event

    except Exception as e:
        print(f"Error: {str(e)}")
        emit_metric("UnknownFailures", "UnhandledException")
        raise
