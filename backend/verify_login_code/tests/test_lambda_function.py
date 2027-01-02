import importlib
import json
import time
from datetime import datetime, timedelta, timezone

import boto3
import pytest
from moto import mock_aws

PHONE_NUMBER = '+12025550123'
DDB_PHONE_NUMBER = '12025550123'
UNREGISTERED_PHONE_NUMBER = '+12025550199'
CORRECT_CODE = '123456'
CODE_DID_NOT_WORK = {'message': "That code didn't work. Please try again or request a new code."}
UNABLE_TO_LOG_IN = {'message': 'Unable to log in. Please contact MathPracs.'}


@pytest.fixture
def lambda_function(monkeypatch):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'testing')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'testing')
    monkeypatch.setenv('STUDENTS_METADATA_TABLE_NAME', 'StudentsMetadataV2')
    monkeypatch.setenv('LOGIN_ATTEMPTS_TABLE_NAME', 'LoginAttempts')
    monkeypatch.setenv('USER_POOL_ID', 'us-east-1_test')
    monkeypatch.setenv('USER_POOL_CLIENT_ID', 'client-test')
    monkeypatch.setenv('USER_POOL_CLIENT_SECRET_ARN', 'arn:aws:secretsmanager:us-east-1:000000000000:secret:test')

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
        module.login_calls = []
        module.emitted_metrics = []
        monkeypatch.setattr(module, 'get_client_secret', lambda: 'client-secret')
        monkeypatch.setattr(module, 'ensure_cognito_user_exists', lambda client, user_pool_id, username: None)

        def log_in(client, user_pool_id, user_pool_client_id, username, secret_hash, code):
            module.login_calls.append(username)
            return {'IdToken': 'id.token.value', 'RefreshToken': 'refresh-token-value'} if code == CORRECT_CODE else None

        monkeypatch.setattr(module, 'log_in_with_code', log_in)
        monkeypatch.setattr(module, 'emit_metric', lambda metric_name, reason: module.emitted_metrics.append(f'{metric_name}/{reason}'))
        yield module


def login_attempts(lambda_function):
    return lambda_function.dynamodb.Table('LoginAttempts')


def attempts_item(lambda_function):
    return login_attempts(lambda_function).get_item(Key={'phoneNumber': DDB_PHONE_NUMBER}).get('Item')


def code_was_sent(lambda_function, seconds_ago=60, failed_attempts=None):
    item = {'phoneNumber': DDB_PHONE_NUMBER, 'codeSentAt': int(time.time()) - seconds_ago}
    if failed_attempts is not None:
        item['failedAttempts'] = failed_attempts
    login_attempts(lambda_function).put_item(Item=item)


def verify(lambda_function, code, phone_number=PHONE_NUMBER) -> dict:
    return lambda_function.lambda_handler({'body': json.dumps({'phoneNumber': phone_number, 'code': code})}, None)


def status_and_body(response: dict) -> tuple:
    return response['statusCode'], json.loads(response['body'])


def test_an_unregistered_number_gets_the_same_answer_as_a_wrong_code(lambda_function):
    status, body = status_and_body(verify(lambda_function, '000000', phone_number=UNREGISTERED_PHONE_NUMBER))

    assert status == 401
    assert body == CODE_DID_NOT_WORK
    assert lambda_function.login_calls == []


def test_a_code_is_not_counted_when_no_code_was_sent(lambda_function):
    status, body = status_and_body(verify(lambda_function, '000000'))

    assert status == 401
    assert body == CODE_DID_NOT_WORK
    assert attempts_item(lambda_function) is None
    assert lambda_function.login_calls == []


def test_repeated_guesses_without_a_sent_code_never_lock_the_number(lambda_function):
    for _ in range(10):
        status, _ = status_and_body(verify(lambda_function, '000000'))
        assert status == 401

    assert attempts_item(lambda_function) is None
    assert 'LoginSecurity/NumberLocked' not in lambda_function.emitted_metrics


def test_a_code_sent_more_than_ten_minutes_ago_is_not_counted(lambda_function):
    code_was_sent(lambda_function, seconds_ago=10 * 60 + 1)

    status, body = status_and_body(verify(lambda_function, CORRECT_CODE))

    assert status == 401
    assert body == CODE_DID_NOT_WORK
    assert 'failedAttempts' not in attempts_item(lambda_function)
    assert lambda_function.login_calls == []


def test_a_wrong_code_counts_one_attempt_and_sets_an_expiry(lambda_function):
    code_was_sent(lambda_function)

    status, body = status_and_body(verify(lambda_function, '000000'))

    assert status == 401
    assert body == CODE_DID_NOT_WORK
    item = attempts_item(lambda_function)
    assert item['failedAttempts'] == 1
    assert int(item['expiresAt']) > int(time.time())
    assert lambda_function.emitted_metrics == ['LoginSecurity/CodeRejected']


def test_the_fifth_wrong_code_locks_the_number(lambda_function):
    code_was_sent(lambda_function, failed_attempts=4)

    status, body = status_and_body(verify(lambda_function, '000000'))

    assert status == 403
    assert body == UNABLE_TO_LOG_IN
    item = attempts_item(lambda_function)
    assert item['failedAttempts'] == 5
    locked_at = datetime.fromisoformat(item['lockedAt'])
    assert datetime.now(timezone.utc) - locked_at < timedelta(minutes=1)
    assert int(item['expiresAt']) >= int(time.time()) + 60 * 60 - 5
    assert 'LoginSecurity/NumberLocked' in lambda_function.emitted_metrics


def test_a_locked_number_cannot_log_in_even_with_the_right_code(lambda_function):
    code_was_sent(lambda_function, failed_attempts=5)

    status, body = status_and_body(verify(lambda_function, CORRECT_CODE))

    assert status == 403
    assert body == UNABLE_TO_LOG_IN
    assert lambda_function.login_calls == []


def test_the_right_code_sets_both_login_cookies_and_resets_the_attempts(lambda_function):
    code_was_sent(lambda_function, failed_attempts=2)

    response = verify(lambda_function, CORRECT_CODE)

    assert response['statusCode'] == 200
    assert json.loads(response['body']) == {}
    assert response['headers'] == {'Content-Type': 'application/json'}
    assert response['multiValueHeaders']['Set-Cookie'] == [
        '__Host-id_token=id.token.value; Max-Age=1209600; Path=/; Secure; HttpOnly; SameSite=Strict',
        '__Host-refresh_token=refresh-token-value; Max-Age=1209600; Path=/; Secure; HttpOnly; SameSite=Strict',
    ]
    assert attempts_item(lambda_function) is None
    assert lambda_function.login_calls == [DDB_PHONE_NUMBER]


def test_tokens_are_never_returned_in_the_body(lambda_function):
    code_was_sent(lambda_function)

    response = verify(lambda_function, CORRECT_CODE)

    assert 'id.token.value' not in response['body']
    assert 'refresh-token-value' not in response['body']


def test_a_missing_code_is_rejected_without_counting(lambda_function):
    code_was_sent(lambda_function)

    status, body = status_and_body(verify(lambda_function, ''))

    assert status == 401
    assert body == CODE_DID_NOT_WORK
    assert 'failedAttempts' not in attempts_item(lambda_function)


def test_an_invalid_number_is_rejected(lambda_function):
    status, _ = status_and_body(verify(lambda_function, CORRECT_CODE, phone_number='+1555'))

    assert status == 400


class FakeCloudWatch:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, Namespace, MetricData):
        self.metrics += [(Namespace, metric['MetricName'], metric['Dimensions'][0]['Value']) for metric in MetricData]


def test_a_failure_is_counted_by_its_reason_and_for_the_whole_lambda(lambda_function, monkeypatch):
    monkeypatch.setenv('AWS_LAMBDA_FUNCTION_NAME', 'mathpracs-web-app-verify-login-code')
    module = importlib.reload(lambda_function)
    module.cloudwatch_client = FakeCloudWatch()

    module.emit_metric('UnknownFailures', 'UnhandledException')

    assert module.cloudwatch_client.metrics == [
        ('MathPracs/WebApp', 'UnknownFailures', 'UnhandledException'),
        ('MathPracs/WebApp', 'Failures', 'mathpracs-web-app-verify-login-code'),
    ]


def test_login_security_metrics_do_not_count_as_failures_since_they_have_their_own_alarms(lambda_function, monkeypatch):
    monkeypatch.setenv('AWS_LAMBDA_FUNCTION_NAME', 'mathpracs-web-app-verify-login-code')
    module = importlib.reload(lambda_function)
    module.cloudwatch_client = FakeCloudWatch()

    module.emit_metric('LoginSecurity', 'CodeRejected')

    assert module.cloudwatch_client.metrics == [('MathPracs/WebApp', 'LoginSecurity', 'CodeRejected')]
