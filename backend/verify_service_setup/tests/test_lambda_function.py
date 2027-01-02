import importlib
from unittest.mock import MagicMock

import pytest
from moto import mock_aws
from twilio.base.exceptions import TwilioRestException

PROPERTIES = {
    'FriendlyName': 'MathPracs',
    'CodeLength': '6',
    'DoNotShareWarningEnabled': 'false',
    'RateLimitUniqueName': 'phone-number',
    'RateLimitDescription': 'Login codes per phone number',
    'RateLimitMax': '10',
    'RateLimitIntervalSeconds': '86400',
}


@pytest.fixture
def twilio():
    client = MagicMock()
    services = client.verify.v2.services
    services.create.return_value = MagicMock(sid='VA-new')
    service = services.return_value
    service.rate_limits.list.return_value = []
    service.rate_limits.create.return_value = MagicMock(sid='RK-new')
    service.rate_limits.return_value.buckets.list.return_value = []
    service.rate_limits.return_value.buckets.create.return_value = MagicMock(sid='BL-new')
    return client


@pytest.fixture
def lambda_function(monkeypatch, twilio):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'testing')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'testing')
    monkeypatch.setenv('TWILIO_CREDENTIALS_SECRET_NAME', 'twilio')

    with mock_aws():
        module = importlib.reload(importlib.import_module('handler.lambda_function'))
        module.emitted_metrics = []
        monkeypatch.setattr(module, 'get_secrets', lambda secret_name: {
            'twilioAccountSid': 'AC-test',
            'twilioApiKeySid': 'SK-test',
            'twilioApiKeySecret': 'twilio-secret',
        })
        monkeypatch.setattr(module, 'Client', lambda *args: twilio)
        monkeypatch.setattr(module, 'emit_metric', lambda metric_name, reason: module.emitted_metrics.append(f'{metric_name}/{reason}'))
        yield module


def event(request_type: str, physical_resource_id: str = None) -> dict:
    result = {'RequestType': request_type, 'ResourceProperties': dict(PROPERTIES)}
    if physical_resource_id:
        result['PhysicalResourceId'] = physical_resource_id
    return result


def test_create_makes_the_verify_service_with_its_daily_rate_limit(lambda_function, twilio):
    response = lambda_function.lambda_handler(event('Create'), None)

    assert response == {'PhysicalResourceId': 'VA-new'}
    services = twilio.verify.v2.services
    services.create.assert_called_once_with(friendly_name='MathPracs', code_length=6, do_not_share_warning_enabled=False)
    services.return_value.rate_limits.create.assert_called_once_with(unique_name='phone-number', description='Login codes per phone number')
    services.return_value.rate_limits.return_value.buckets.create.assert_called_once_with(max=10, interval=86400)


def test_update_changes_the_service_and_the_existing_rate_limit_and_bucket(lambda_function, twilio):
    service = twilio.verify.v2.services.return_value
    service.rate_limits.list.return_value = [MagicMock(unique_name='other', sid='RK-other'), MagicMock(unique_name='phone-number', sid='RK-existing')]
    service.rate_limits.return_value.buckets.list.return_value = [MagicMock(sid='BL-existing')]

    response = lambda_function.lambda_handler(event('Update', 'VA-existing'), None)

    assert response == {'PhysicalResourceId': 'VA-existing'}
    service.update.assert_called_once_with(friendly_name='MathPracs', code_length=6, do_not_share_warning_enabled=False)
    service.rate_limits.create.assert_not_called()
    service.rate_limits.return_value.update.assert_called_once_with(description='Login codes per phone number')
    service.rate_limits.return_value.buckets.create.assert_not_called()
    service.rate_limits.return_value.buckets.return_value.update.assert_called_once_with(max=10, interval=86400)


def test_update_recreates_a_missing_rate_limit(lambda_function, twilio):
    response = lambda_function.lambda_handler(event('Update', 'VA-existing'), None)

    assert response == {'PhysicalResourceId': 'VA-existing'}
    twilio.verify.v2.services.return_value.rate_limits.create.assert_called_once()
    twilio.verify.v2.services.return_value.rate_limits.return_value.buckets.create.assert_called_once()


def test_delete_removes_the_verify_service(lambda_function, twilio):
    response = lambda_function.lambda_handler(event('Delete', 'VA-existing'), None)

    assert response == {'PhysicalResourceId': 'VA-existing'}
    twilio.verify.v2.services.assert_called_with('VA-existing')
    twilio.verify.v2.services.return_value.delete.assert_called_once()


def test_delete_skips_an_id_that_is_not_a_verify_service(lambda_function, twilio):
    response = lambda_function.lambda_handler(event('Delete', 'failed-create-placeholder'), None)

    assert response == {'PhysicalResourceId': 'failed-create-placeholder'}
    twilio.verify.v2.services.return_value.delete.assert_not_called()


def test_delete_of_an_already_deleted_service_succeeds(lambda_function, twilio):
    twilio.verify.v2.services.return_value.delete.side_effect = TwilioRestException(status=404, uri='/Services/VA-gone', msg='Not found')

    response = lambda_function.lambda_handler(event('Delete', 'VA-gone'), None)

    assert response == {'PhysicalResourceId': 'VA-gone'}
    assert lambda_function.emitted_metrics == []


def test_a_failed_delete_raises_and_emits_metrics(lambda_function, twilio):
    twilio.verify.v2.services.return_value.delete.side_effect = TwilioRestException(status=500, uri='/Services/VA-existing', msg='Server error')

    with pytest.raises(TwilioRestException):
        lambda_function.lambda_handler(event('Delete', 'VA-existing'), None)

    assert lambda_function.emitted_metrics == ['APIFailure/TwilioVerifyServiceDeleteFailed', 'UnknownFailures/UnhandledException']


def test_a_failed_create_raises_and_emits_metrics(lambda_function, twilio):
    twilio.verify.v2.services.create.side_effect = TwilioRestException(status=400, uri='/Services', msg='Bad request')

    with pytest.raises(TwilioRestException):
        lambda_function.lambda_handler(event('Create'), None)

    assert lambda_function.emitted_metrics == ['APIFailure/TwilioVerifyServiceCreateFailed', 'UnknownFailures/UnhandledException']


def test_a_failed_rate_limit_setup_raises_and_emits_metrics(lambda_function, twilio):
    twilio.verify.v2.services.return_value.rate_limits.create.side_effect = TwilioRestException(status=400, uri='/RateLimits', msg='Bad request')

    with pytest.raises(TwilioRestException):
        lambda_function.lambda_handler(event('Create'), None)

    assert lambda_function.emitted_metrics == ['APIFailure/TwilioVerifyRateLimitSetupFailed', 'UnknownFailures/UnhandledException']


def test_a_failed_update_raises_and_emits_metrics(lambda_function, twilio):
    twilio.verify.v2.services.return_value.update.side_effect = TwilioRestException(status=400, uri='/Services/VA-existing', msg='Bad request')

    with pytest.raises(TwilioRestException):
        lambda_function.lambda_handler(event('Update', 'VA-existing'), None)

    assert lambda_function.emitted_metrics == ['APIFailure/TwilioVerifyServiceUpdateFailed', 'UnknownFailures/UnhandledException']


def test_an_unknown_request_type_raises(lambda_function):
    with pytest.raises(ValueError):
        lambda_function.lambda_handler(event('Rollback', 'VA-existing'), None)

    assert lambda_function.emitted_metrics == ['UnknownFailures/UnhandledException']


def test_only_rate_limit_and_unavailable_errors_are_retried(lambda_function):
    assert lambda_function.is_transient_twilio_error(TwilioRestException(status=429, uri='/', msg='Too many'))
    assert lambda_function.is_transient_twilio_error(TwilioRestException(status=503, uri='/', msg='Unavailable'))
    assert not lambda_function.is_transient_twilio_error(TwilioRestException(status=400, uri='/', msg='Bad request'))
    assert not lambda_function.is_transient_twilio_error(ValueError('not a Twilio error'))


class FakeCloudWatch:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, Namespace, MetricData):
        self.metrics += [(Namespace, metric['MetricName'], metric['Dimensions'][0]['Value']) for metric in MetricData]


def test_a_failure_is_counted_by_its_reason_and_for_the_whole_lambda(lambda_function, monkeypatch):
    monkeypatch.setenv('AWS_LAMBDA_FUNCTION_NAME', 'mathpracs-web-app-verify-service-setup')
    module = importlib.reload(lambda_function)
    module.cloudwatch_client = FakeCloudWatch()

    module.emit_metric('UnknownFailures', 'UnhandledException')

    assert module.cloudwatch_client.metrics == [
        ('MathPracs/WebApp', 'UnknownFailures', 'UnhandledException'),
        ('MathPracs/WebApp', 'Failures', 'mathpracs-web-app-verify-service-setup'),
    ]
