import json
import os
from typing import Dict, Union

import boto3
from aws_lambda_typing import context as lambda_context
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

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
        secrets = get_secrets(os.environ.get(ENV_TWILIO_CREDENTIALS_SECRET_NAME))
        twilio_client = Client(secrets[SECRET_KEY_TWILIO_API_KEY_SID], secrets[SECRET_KEY_TWILIO_API_KEY_SECRET], secrets[SECRET_KEY_TWILIO_ACCOUNT_SID])
        verify_service_sid = os.environ.get(ENV_VERIFY_SERVICE_SID)

        phone_number = PHONE_NUMBER_PREFIX + event[EVENT_KEY_USER_NAME]
        code = event[EVENT_KEY_REQUEST][REQUEST_KEY_CHALLENGE_ANSWER]

        try:
            answer_correct = check_verification_code(twilio_client, verify_service_sid, phone_number, code)
        except TwilioRestException as e:
            if e.status == HTTP_STATUS_NOT_FOUND or e.code == TWILIO_ERROR_CODE_MAX_CHECK_ATTEMPTS:
                print(f"Verification not checkable (status {e.status}, code {e.code})")
                answer_correct = False
            else:
                print(f"Failed to check verification code: {e}")
                emit_metric("APIFailure", "TwilioVerificationCheckFailed")
                raise

        print(f"Verification code {'approved' if answer_correct else 'rejected'}")
        event[EVENT_KEY_RESPONSE][RESPONSE_KEY_ANSWER_CORRECT] = answer_correct
        return event

    except Exception as e:
        print(f"Error: {str(e)}")
        emit_metric("UnknownFailures", "UnhandledException")
        raise


def get_secrets(secret_name: str) -> Dict[str, str]:
    client = boto3.client(AWS_SERVICE_SECRETSMANAGER)
    response = client.get_secret_value(SecretId=secret_name)
    return json.loads(response['SecretString'])


def check_verification_code(twilio_client: Client, verify_service_sid: str, phone_number: str, code: str) -> bool:
    verification_check = twilio_client.verify.v2.services(verify_service_sid).verification_checks.create(
        to=phone_number,
        code=code
    )
    return verification_check.status == TWILIO_VERIFICATION_STATUS_APPROVED
