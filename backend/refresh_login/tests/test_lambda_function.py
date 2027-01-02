import base64
import importlib
import json

import pytest
from moto import mock_aws

USERNAME = '12025550123'
CLEARED_COOKIES = [
    '__Host-id_token=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Strict',
    '__Host-refresh_token=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Strict',
]
SESSION_EXPIRED = {'message': 'Your session has expired. Please log in again.'}


def id_token_for(claims: dict) -> str:
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip('=')
    return f'header.{payload}.signature'


class FakeCognito:
    class exceptions:
        class NotAuthorizedException(Exception):
            pass

    def __init__(self):
        self.calls = []
        self.reject = False

    def admin_initiate_auth(self, **kwargs):
        self.calls.append(kwargs)
        if self.reject:
            raise self.exceptions.NotAuthorizedException('Refresh Token has been revoked')
        return {'AuthenticationResult': {'IdToken': 'new.id.token', 'AccessToken': 'new-access-token', 'ExpiresIn': 300}}


@pytest.fixture
def cognito():
    return FakeCognito()


@pytest.fixture
def lambda_function(monkeypatch, cognito):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'testing')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'testing')
    monkeypatch.setenv('USER_POOL_ID', 'us-east-1_test')
    monkeypatch.setenv('USER_POOL_CLIENT_ID', 'client-test')
    monkeypatch.setenv('USER_POOL_CLIENT_SECRET_ARN', 'arn:aws:secretsmanager:us-east-1:000000000000:secret:test')

    with mock_aws():
        module = importlib.reload(importlib.import_module('handler.lambda_function'))
        module.emitted_metrics = []
        real_client = module.boto3.client
        monkeypatch.setattr(module.boto3, 'client', lambda service, *args, **kwargs: cognito if service == 'cognito-idp' else real_client(service, *args, **kwargs))
        monkeypatch.setattr(module, 'get_client_secret', lambda: 'client-secret')
        monkeypatch.setattr(module, 'emit_metric', lambda metric_name, reason: module.emitted_metrics.append(f'{metric_name}/{reason}'))
        yield module


def refresh(lambda_function, cookie_header=None, header_name='cookie') -> dict:
    headers = {header_name: cookie_header} if cookie_header is not None else {}
    return lambda_function.lambda_handler({'headers': headers}, None)


def both_cookies(id_token: str) -> str:
    return f'other=1; __Host-id_token={id_token}; __Host-refresh_token=refresh-token-value'


def test_a_valid_refresh_token_sets_a_new_id_token_cookie(lambda_function, cognito):
    response = refresh(lambda_function, both_cookies(id_token_for({'cognito:username': USERNAME})))

    assert response['statusCode'] == 200
    assert json.loads(response['body']) == {}
    assert response['multiValueHeaders']['Set-Cookie'] == [
        '__Host-id_token=new.id.token; Max-Age=1209600; Path=/; Secure; HttpOnly; SameSite=Strict',
    ]
    assert cognito.calls[0]['AuthFlow'] == 'REFRESH_TOKEN_AUTH'
    assert cognito.calls[0]['AuthParameters']['REFRESH_TOKEN'] == 'refresh-token-value'


def test_the_secret_hash_is_computed_for_the_username_in_the_id_token(lambda_function, cognito):
    refresh(lambda_function, both_cookies(id_token_for({'cognito:username': USERNAME})))

    expected = lambda_function.compute_secret_hash('client-secret', 'client-test', USERNAME)
    assert cognito.calls[0]['AuthParameters']['SECRET_HASH'] == expected


def test_the_cookie_header_is_found_whatever_its_case(lambda_function, cognito):
    response = refresh(lambda_function, both_cookies(id_token_for({'cognito:username': USERNAME})), header_name='Cookie')

    assert response['statusCode'] == 200


def test_tokens_are_never_returned_in_the_body(lambda_function):
    response = refresh(lambda_function, both_cookies(id_token_for({'cognito:username': USERNAME})))

    assert 'new.id.token' not in response['body']
    assert 'new-access-token' not in response['body']


def test_no_cookies_returns_401_and_clears_both_cookies(lambda_function, cognito):
    response = refresh(lambda_function)

    assert response['statusCode'] == 401
    assert json.loads(response['body']) == SESSION_EXPIRED
    assert response['multiValueHeaders']['Set-Cookie'] == CLEARED_COOKIES
    assert cognito.calls == []


def test_a_missing_refresh_token_cookie_returns_401(lambda_function, cognito):
    response = refresh(lambda_function, f'__Host-id_token={id_token_for({"cognito:username": USERNAME})}')

    assert response['statusCode'] == 401
    assert cognito.calls == []


@pytest.mark.parametrize('id_token', [
    'not-a-jwt',
    'header.!!!not-base64!!!.signature',
    id_token_for({'sub': 'no-username'}),
    id_token_for({'cognito:username': 'not-digits'}),
])
def test_an_unreadable_id_token_returns_401_without_calling_cognito(lambda_function, cognito, id_token):
    response = refresh(lambda_function, both_cookies(id_token))

    assert response['statusCode'] == 401
    assert response['multiValueHeaders']['Set-Cookie'] == CLEARED_COOKIES
    assert cognito.calls == []


def test_a_rejected_refresh_token_returns_401_and_clears_both_cookies(lambda_function, cognito):
    cognito.reject = True

    response = refresh(lambda_function, both_cookies(id_token_for({'cognito:username': USERNAME})))

    assert response['statusCode'] == 401
    assert json.loads(response['body']) == SESSION_EXPIRED
    assert response['multiValueHeaders']['Set-Cookie'] == CLEARED_COOKIES


def test_an_unexpected_error_returns_500_and_emits_a_metric(lambda_function, monkeypatch):
    def fail():
        raise RuntimeError('Secrets Manager unavailable')

    monkeypatch.setattr(lambda_function, 'get_client_secret', fail)

    response = refresh(lambda_function, both_cookies(id_token_for({'cognito:username': USERNAME})))

    assert response['statusCode'] == 500
    assert json.loads(response['body']) == {'message': 'Something went wrong. Please try again later.'}
    assert lambda_function.emitted_metrics == ['UnknownFailures/UnhandledException']


def test_responses_have_no_cors_headers(lambda_function):
    response = refresh(lambda_function, both_cookies(id_token_for({'cognito:username': USERNAME})))

    assert response['headers'] == {'Content-Type': 'application/json'}


class FakeCloudWatch:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, Namespace, MetricData):
        self.metrics += [(Namespace, metric['MetricName'], metric['Dimensions'][0]['Value']) for metric in MetricData]


def test_a_failure_is_counted_by_its_reason_and_for_the_whole_lambda(lambda_function, monkeypatch):
    monkeypatch.setenv('AWS_LAMBDA_FUNCTION_NAME', 'mathpracs-web-app-refresh-login')
    module = importlib.reload(lambda_function)
    module.cloudwatch_client = FakeCloudWatch()

    module.emit_metric('UnknownFailures', 'UnhandledException')

    assert module.cloudwatch_client.metrics == [
        ('MathPracs/WebApp', 'UnknownFailures', 'UnhandledException'),
        ('MathPracs/WebApp', 'Failures', 'mathpracs-web-app-refresh-login'),
    ]
