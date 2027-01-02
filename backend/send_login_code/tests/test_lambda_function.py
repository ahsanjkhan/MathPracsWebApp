import importlib
import json
import time
from datetime import datetime, timedelta, timezone

import boto3
import pytest
from moto import mock_aws
from twilio.base.exceptions import TwilioRestException

PHONE_NUMBER = '+12025550123'
DDB_PHONE_NUMBER = '12025550123'
UNREGISTERED_PHONE_NUMBER = '+12025550199'


@pytest.fixture
def lambda_function(monkeypatch):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'testing')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'testing')
    monkeypatch.setenv('STUDENTS_METADATA_TABLE_NAME', 'StudentsMetadataV2')
    monkeypatch.setenv('LOGIN_ATTEMPTS_TABLE_NAME', 'LoginAttempts')
    monkeypatch.setenv('TWILIO_CREDENTIALS_SECRET_NAME', 'twilio')
    monkeypatch.setenv('TURNSTILE_CREDENTIALS_SECRET_NAME', 'turnstile')
    monkeypatch.setenv('VERIFY_SERVICE_SID', 'VA-test')
    monkeypatch.setenv('VERIFY_RATE_LIMIT_UNIQUE_NAME', 'phone-number')

    with mock_aws():
        dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
        metadata_table = dynamodb.create_table(
            TableName='StudentsMetadataV2',
            KeySchema=[{'AttributeName': 'studentName', 'KeyType': 'HASH'}],
            AttributeDefinitions=[{'AttributeName': 'studentName', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )
        dynamodb.create_table(
            TableName='LoginAttempts',
            KeySchema=[{'AttributeName': 'phoneNumber', 'KeyType': 'HASH'}],
            AttributeDefinitions=[{'AttributeName': 'phoneNumber', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )
        metadata_table.put_item(Item={'studentName': 'Maya', 'phoneNumbers': {DDB_PHONE_NUMBER: {'sessionReminders': True}}})

        module = importlib.reload(importlib.import_module('handler.lambda_function'))
        module.sent_codes = []
        module.emitted_metrics = []
        monkeypatch.setattr(module, 'get_secrets', lambda secret_name: {
            'turnstileSecretKey': 'turnstile-secret',
            'twilioAccountSid': 'AC-test',
            'twilioApiKeySid': 'SK-test',
            'twilioApiKeySecret': 'twilio-secret',
        })
        monkeypatch.setattr(module, 'verify_turnstile_token', lambda secret_key, token: {'success': token == 'valid-token'})
        monkeypatch.setattr(module, 'send_verification_code', lambda client, service_sid, rate_limit, phone_number: module.sent_codes.append(phone_number))
        monkeypatch.setattr(module, 'emit_metric', lambda metric_name, reason: module.emitted_metrics.append(f'{metric_name}/{reason}'))
        yield module


def login_attempts(lambda_function):
    return lambda_function.dynamodb.Table('LoginAttempts')


def send_code(lambda_function, phone_number=PHONE_NUMBER, turnstile_token='valid-token') -> tuple:
    response = lambda_function.lambda_handler({'body': json.dumps({'phoneNumber': phone_number, 'turnstileToken': turnstile_token})}, None)
    return response['statusCode'], json.loads(response['body'])


def test_a_failed_turnstile_check_never_sends_a_code(lambda_function):
    status, body = send_code(lambda_function, turnstile_token='bad-token')

    assert status == 403
    assert body == {'message': 'Security check failed. Please refresh the page and try again.'}
    assert lambda_function.sent_codes == []
    assert lambda_function.emitted_metrics == ['LoginSecurity/TurnstileRejected']


def test_an_unregistered_number_is_told_so_and_gets_no_code(lambda_function):
    status, body = send_code(lambda_function, phone_number=UNREGISTERED_PHONE_NUMBER)

    assert status == 404
    assert body == {'message': "This number isn't registered with MathPracs. Please check the number or contact us."}
    assert lambda_function.sent_codes == []


def test_an_invalid_number_is_rejected(lambda_function):
    status, _ = send_code(lambda_function, phone_number='+1555')

    assert status == 400
    assert lambda_function.sent_codes == []


def test_sending_a_code_records_when_it_was_sent_and_when_the_record_expires(lambda_function):
    before = int(time.time())

    status, body = send_code(lambda_function)

    assert status == 200
    assert body == {'message': 'We sent a code to +1 202-555-0123.'}
    assert lambda_function.sent_codes == [PHONE_NUMBER]
    item = login_attempts(lambda_function).get_item(Key={'phoneNumber': DDB_PHONE_NUMBER})['Item']
    assert before <= int(item['codeSentAt']) <= int(time.time())
    assert int(item['expiresAt']) == int(item['codeSentAt']) + 60 * 60


def test_sending_a_code_keeps_earlier_wrong_attempts(lambda_function):
    login_attempts(lambda_function).put_item(Item={'phoneNumber': DDB_PHONE_NUMBER, 'failedAttempts': 2})

    status, _ = send_code(lambda_function)

    assert status == 200
    assert login_attempts(lambda_function).get_item(Key={'phoneNumber': DDB_PHONE_NUMBER})['Item']['failedAttempts'] == 2


def test_a_locked_number_gets_no_code(lambda_function):
    locked_at = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
    login_attempts(lambda_function).put_item(Item={'phoneNumber': DDB_PHONE_NUMBER, 'failedAttempts': 5, 'lockedAt': locked_at})

    status, body = send_code(lambda_function)

    assert status == 403
    assert body == {'message': 'Unable to log in. Please contact MathPracs.'}
    assert lambda_function.sent_codes == []


def test_a_lock_older_than_an_hour_is_cleared_and_a_code_is_sent(lambda_function):
    locked_at = (datetime.now(timezone.utc) - timedelta(minutes=61)).isoformat()
    login_attempts(lambda_function).put_item(Item={'phoneNumber': DDB_PHONE_NUMBER, 'failedAttempts': 5, 'lockedAt': locked_at})

    status, _ = send_code(lambda_function)

    assert status == 200
    assert lambda_function.sent_codes == [PHONE_NUMBER]
    item = login_attempts(lambda_function).get_item(Key={'phoneNumber': DDB_PHONE_NUMBER})['Item']
    assert 'failedAttempts' not in item
    assert 'lockedAt' not in item


def test_five_wrong_attempts_without_a_lock_time_still_count_as_locked(lambda_function):
    login_attempts(lambda_function).put_item(Item={'phoneNumber': DDB_PHONE_NUMBER, 'failedAttempts': 5})

    status, _ = send_code(lambda_function)

    assert status == 403
    assert lambda_function.sent_codes == []


def test_reaching_the_daily_code_limit_returns_429(lambda_function, monkeypatch):
    def raise_limit(client, service_sid, rate_limit, phone_number):
        raise TwilioRestException(status=429, uri='/Verifications', msg='Max send attempts reached', code=60203)

    monkeypatch.setattr(lambda_function, 'send_verification_code', raise_limit)

    status, body = send_code(lambda_function)

    assert status == 429
    assert body == {'message': 'Limit exceeded. Please try again later.'}
    assert login_attempts(lambda_function).get_item(Key={'phoneNumber': DDB_PHONE_NUMBER}).get('Item') is None


def test_responses_have_no_cors_headers(lambda_function):
    response = lambda_function.lambda_handler({'body': json.dumps({'phoneNumber': PHONE_NUMBER, 'turnstileToken': 'valid-token'})}, None)

    assert response['headers'] == {'Content-Type': 'application/json'}


def test_warmup_returns_without_sending(lambda_function, monkeypatch):
    monkeypatch.setattr(lambda_function, 'warm_up', lambda: None)

    assert lambda_function.lambda_handler({'warmup': True}, None) == {}
    assert lambda_function.sent_codes == []


class FakeCloudWatch:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, Namespace, MetricData):
        self.metrics += [(Namespace, metric['MetricName'], metric['Dimensions'][0]['Value']) for metric in MetricData]


def test_a_failure_is_counted_by_its_reason_and_for_the_whole_lambda(lambda_function, monkeypatch):
    monkeypatch.setenv('AWS_LAMBDA_FUNCTION_NAME', 'mathpracs-web-app-send-login-code')
    module = importlib.reload(lambda_function)
    module.cloudwatch_client = FakeCloudWatch()

    module.emit_metric('UnknownFailures', 'UnhandledException')

    assert module.cloudwatch_client.metrics == [
        ('MathPracs/WebApp', 'UnknownFailures', 'UnhandledException'),
        ('MathPracs/WebApp', 'Failures', 'mathpracs-web-app-send-login-code'),
    ]


def test_login_security_metrics_do_not_count_as_failures_since_they_have_their_own_alarms(lambda_function, monkeypatch):
    monkeypatch.setenv('AWS_LAMBDA_FUNCTION_NAME', 'mathpracs-web-app-send-login-code')
    module = importlib.reload(lambda_function)
    module.cloudwatch_client = FakeCloudWatch()

    module.emit_metric('LoginSecurity', 'TurnstileRejected')

    assert module.cloudwatch_client.metrics == [('MathPracs/WebApp', 'LoginSecurity', 'TurnstileRejected')]
