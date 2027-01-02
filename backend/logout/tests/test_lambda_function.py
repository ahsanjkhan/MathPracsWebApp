import importlib
import json

import pytest
from moto import mock_aws

CLEARED_COOKIES = [
    '__Host-id_token=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Strict',
    '__Host-refresh_token=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Strict',
]
LOGGED_OUT = {'message': 'You have been logged out.'}


class FakeCognito:
    class exceptions:
        class UnauthorizedException(Exception):
            pass

    def __init__(self):
        self.revoked = []
        self.reject = False

    def revoke_token(self, **kwargs):
        if self.reject:
            raise self.exceptions.UnauthorizedException('Invalid token')
        self.revoked.append(kwargs)


@pytest.fixture
def cognito():
    return FakeCognito()


@pytest.fixture
def lambda_function(monkeypatch, cognito):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'testing')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'testing')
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


def logout(lambda_function, cookie_header=None) -> dict:
    headers = {'cookie': cookie_header} if cookie_header is not None else {}
    return lambda_function.lambda_handler({'headers': headers}, None)


def test_logout_revokes_the_refresh_token_from_its_cookie_and_clears_both_cookies(lambda_function, cognito):
    response = logout(lambda_function, '__Host-id_token=a.b.c; __Host-refresh_token=refresh-token-value')

    assert response['statusCode'] == 200
    assert json.loads(response['body']) == LOGGED_OUT
    assert response['multiValueHeaders']['Set-Cookie'] == CLEARED_COOKIES
    assert cognito.revoked == [{'Token': 'refresh-token-value', 'ClientId': 'client-test', 'ClientSecret': 'client-secret'}]


def test_logout_without_cookies_still_clears_them_and_revokes_nothing(lambda_function, cognito):
    response = logout(lambda_function)

    assert response['statusCode'] == 200
    assert response['multiValueHeaders']['Set-Cookie'] == CLEARED_COOKIES
    assert cognito.revoked == []


def test_an_already_invalid_refresh_token_still_logs_out(lambda_function, cognito):
    cognito.reject = True

    response = logout(lambda_function, '__Host-refresh_token=revoked-token')

    assert response['statusCode'] == 200
    assert json.loads(response['body']) == LOGGED_OUT
    assert response['multiValueHeaders']['Set-Cookie'] == CLEARED_COOKIES


def test_an_unexpected_error_returns_500_clears_the_cookies_and_emits_a_metric(lambda_function, monkeypatch):
    def fail():
        raise RuntimeError('Secrets Manager unavailable')

    monkeypatch.setattr(lambda_function, 'get_client_secret', fail)

    response = logout(lambda_function, '__Host-refresh_token=refresh-token-value')

    assert response['statusCode'] == 500
    assert response['multiValueHeaders']['Set-Cookie'] == CLEARED_COOKIES
    assert lambda_function.emitted_metrics == ['UnknownFailures/UnhandledException']


def test_responses_have_no_cors_headers(lambda_function):
    response = logout(lambda_function)

    assert response['headers'] == {'Content-Type': 'application/json'}


class FakeCloudWatch:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, Namespace, MetricData):
        self.metrics += [(Namespace, metric['MetricName'], metric['Dimensions'][0]['Value']) for metric in MetricData]


def test_a_failure_is_counted_by_its_reason_and_for_the_whole_lambda(lambda_function, monkeypatch):
    monkeypatch.setenv('AWS_LAMBDA_FUNCTION_NAME', 'mathpracs-web-app-logout')
    module = importlib.reload(lambda_function)
    module.cloudwatch_client = FakeCloudWatch()

    module.emit_metric('UnknownFailures', 'UnhandledException')

    assert module.cloudwatch_client.metrics == [
        ('MathPracs/WebApp', 'UnknownFailures', 'UnhandledException'),
        ('MathPracs/WebApp', 'Failures', 'mathpracs-web-app-logout'),
    ]
