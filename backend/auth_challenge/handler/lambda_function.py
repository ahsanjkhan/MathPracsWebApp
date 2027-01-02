import json
import os
from typing import Dict, Union

import boto3
from aws_lambda_typing import context as lambda_context
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

from .constants import *

METRICS_NAMESPACE = "MathPracs/WebApp"
FAILURES_METRIC_NAME = "Failures"
cloudwatch_client = boto3.client('cloudwatch')
secretsmanager_client = boto3.client(AWS_SERVICE_SECRETSMANAGER)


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


def lambda_handler(event: Dict[str, Union[str, int, float, bool, None]], context: lambda_context.Context) -> Dict[str, Union[str, int, float, bool, None]]:
    try:
        if event.get(EVENT_KEY_WARMUP):
            warm_up()
            return {}

        trigger_source = event[EVENT_KEY_TRIGGER_SOURCE]
        if trigger_source == TRIGGER_SOURCE_DEFINE_AUTH_CHALLENGE:
            return define_auth_challenge(event)
        if trigger_source == TRIGGER_SOURCE_CREATE_AUTH_CHALLENGE:
            return create_auth_challenge(event)
        if trigger_source == TRIGGER_SOURCE_VERIFY_AUTH_CHALLENGE:
            return verify_auth_challenge(event)
        raise ValueError(f"Unsupported trigger source {trigger_source}")

    except Exception as e:
        print(f"Error: {str(e)}")
        emit_metric("UnknownFailures", "UnhandledException")
        raise


def define_auth_challenge(event: Dict[str, Union[str, int, float, bool, None]]) -> Dict[str, Union[str, int, float, bool, None]]:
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


def create_auth_challenge(event: Dict[str, Union[str, int, float, bool, None]]) -> Dict[str, Union[str, int, float, bool, None]]:
    event[EVENT_KEY_RESPONSE][RESPONSE_KEY_PUBLIC_CHALLENGE_PARAMETERS] = {CHALLENGE_PARAMETER_KEY_CHANNEL: CHALLENGE_CHANNEL_SMS}
    event[EVENT_KEY_RESPONSE][RESPONSE_KEY_PRIVATE_CHALLENGE_PARAMETERS] = {CHALLENGE_PARAMETER_KEY_CHANNEL: CHALLENGE_CHANNEL_SMS}
    event[EVENT_KEY_RESPONSE][RESPONSE_KEY_CHALLENGE_METADATA] = CHALLENGE_METADATA_SMS_CODE
    return event


def verify_auth_challenge(event: Dict[str, Union[str, int, float, bool, None]]) -> Dict[str, Union[str, int, float, bool, None]]:
    secrets = get_secrets(os.environ.get(ENV_TWILIO_CREDENTIALS_SECRET_NAME))
    twilio_client = Client(secrets[SECRET_KEY_TWILIO_API_KEY_SID], secrets[SECRET_KEY_TWILIO_API_KEY_SECRET], secrets[SECRET_KEY_TWILIO_ACCOUNT_SID])
    verify_service_sid = os.environ.get(ENV_VERIFY_SERVICE_SID)

    phone_number = PHONE_NUMBER_PREFIX + event[EVENT_KEY_USER_NAME]
    code = event[EVENT_KEY_REQUEST][REQUEST_KEY_CHALLENGE_ANSWER]

    try:
        answer_correct = check_verification_code(twilio_client, verify_service_sid, phone_number, code)
    except TwilioRestException as e:
        if e.status == HTTP_STATUS_NOT_FOUND or e.code == TWILIO_ERROR_CODE_MAX_CHECK_ATTEMPTS:
            print(f"Verification not checkable (status {e.status}, code {e.code}): {e.msg}")
            answer_correct = False
        else:
            print(f"Failed to check verification code (status {e.status}, code {e.code}): {e.msg}")
            emit_metric("APIFailure", "TwilioVerificationCheckFailed")
            raise

    print(f"Verification code {'approved' if answer_correct else 'rejected'}")
    event[EVENT_KEY_RESPONSE][RESPONSE_KEY_ANSWER_CORRECT] = answer_correct
    return event


def get_secrets(secret_name: str) -> Dict[str, str]:
    response = secretsmanager_client.get_secret_value(SecretId=secret_name)
    return json.loads(response['SecretString'])


def check_verification_code(twilio_client: Client, verify_service_sid: str, phone_number: str, code: str) -> bool:
    verification_check = twilio_client.verify.v2.services(verify_service_sid).verification_checks.create(
        to=phone_number,
        code=code
    )
    return verification_check.status == TWILIO_VERIFICATION_STATUS_APPROVED


def warm_up() -> None:
    try:
        secrets = get_secrets(os.environ.get(ENV_TWILIO_CREDENTIALS_SECRET_NAME))
        twilio_client = Client(secrets[SECRET_KEY_TWILIO_API_KEY_SID], secrets[SECRET_KEY_TWILIO_API_KEY_SECRET], secrets[SECRET_KEY_TWILIO_ACCOUNT_SID])
        twilio_client.verify.v2.services(os.environ.get(ENV_VERIFY_SERVICE_SID)).verification_checks
    except Exception as e:
        print(f"Warm-up failed: {e}")
