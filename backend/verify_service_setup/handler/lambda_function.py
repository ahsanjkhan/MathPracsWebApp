import json
import os
from typing import Dict, Union
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception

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


def lambda_handler(event: Dict[str, Union[str, int, float, bool, None]], context: lambda_context.Context) -> Dict[str, str]:
    try:
        request_type = event[EVENT_KEY_REQUEST_TYPE]
        print(f"Received {request_type} request")

        secrets = get_secrets(os.environ.get(ENV_SECRETS_ARN))
        twilio_client = Client(secrets[SECRET_KEY_TWILIO_ACCOUNT_SID], secrets[SECRET_KEY_TWILIO_AUTH_TOKEN])

        properties = event[EVENT_KEY_RESOURCE_PROPERTIES]
        friendly_name = properties[PROPERTY_FRIENDLY_NAME]
        code_length = int(properties[PROPERTY_CODE_LENGTH])
        do_not_share_warning_enabled = properties[PROPERTY_DO_NOT_SHARE_WARNING_ENABLED] == 'true'

        if request_type == REQUEST_TYPE_CREATE:
            try:
                service_sid = create_verify_service(twilio_client, friendly_name, code_length, do_not_share_warning_enabled)
            except Exception as e:
                print(f"Failed to create Verify Service: {e}")
                emit_metric("APIFailure", "TwilioVerifyServiceCreateFailed")
                raise
            print(f"Created Verify Service {service_sid}")
            return {EVENT_KEY_PHYSICAL_RESOURCE_ID: service_sid}

        service_sid = event[EVENT_KEY_PHYSICAL_RESOURCE_ID]

        if request_type == REQUEST_TYPE_UPDATE:
            try:
                update_verify_service(twilio_client, service_sid, friendly_name, code_length, do_not_share_warning_enabled)
            except Exception as e:
                print(f"Failed to update Verify Service {service_sid}: {e}")
                emit_metric("APIFailure", "TwilioVerifyServiceUpdateFailed")
                raise
            print(f"Updated Verify Service {service_sid}")
            return {EVENT_KEY_PHYSICAL_RESOURCE_ID: service_sid}

        if request_type == REQUEST_TYPE_DELETE:
            if not service_sid.startswith(VERIFY_SERVICE_SID_PREFIX):
                print(f"Skipping delete of {service_sid}, not a Verify Service")
                return {EVENT_KEY_PHYSICAL_RESOURCE_ID: service_sid}
            try:
                delete_verify_service(twilio_client, service_sid)
                print(f"Deleted Verify Service {service_sid}")
            except TwilioRestException as e:
                if e.status != HTTP_STATUS_NOT_FOUND:
                    print(f"Failed to delete Verify Service {service_sid}: {e}")
                    emit_metric("APIFailure", "TwilioVerifyServiceDeleteFailed")
                    raise
                print(f"Verify Service {service_sid} already deleted")
            return {EVENT_KEY_PHYSICAL_RESOURCE_ID: service_sid}

        raise ValueError(f"Unknown request type: {request_type}")

    except Exception as e:
        print(f"Error: {str(e)}")
        emit_metric("UnknownFailures", "UnhandledException")
        raise


def get_secrets(secrets_arn: str) -> Dict[str, str]:
    client = boto3.client(AWS_SERVICE_SECRETSMANAGER)
    response = client.get_secret_value(SecretId=secrets_arn)
    return json.loads(response['SecretString'])


def is_transient_twilio_error(e: Exception) -> bool:
    return isinstance(e, TwilioRestException) and e.status in RETRYABLE_TWILIO_HTTP_STATUSES


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10), retry=retry_if_exception(is_transient_twilio_error))
def create_verify_service(twilio_client: Client, friendly_name: str, code_length: int, do_not_share_warning_enabled: bool) -> str:
    service = twilio_client.verify.v2.services.create(
        friendly_name=friendly_name,
        code_length=code_length,
        do_not_share_warning_enabled=do_not_share_warning_enabled
    )
    return service.sid


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10), retry=retry_if_exception(is_transient_twilio_error))
def update_verify_service(twilio_client: Client, service_sid: str, friendly_name: str, code_length: int, do_not_share_warning_enabled: bool) -> None:
    twilio_client.verify.v2.services(service_sid).update(
        friendly_name=friendly_name,
        code_length=code_length,
        do_not_share_warning_enabled=do_not_share_warning_enabled
    )


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10), retry=retry_if_exception(is_transient_twilio_error))
def delete_verify_service(twilio_client: Client, service_sid: str) -> None:
    twilio_client.verify.v2.services(service_sid).delete()
