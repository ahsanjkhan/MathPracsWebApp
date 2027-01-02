import importlib
from unittest.mock import MagicMock

import pytest
from moto import mock_aws
from twilio.base.exceptions import TwilioRestException

USERNAME = '12025550123'


@pytest.fixture
def twilio():
    return MagicMock()


@pytest.fixture
def lambda_function(monkeypatch, twilio):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'testing')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'testing')
    monkeypatch.setenv('TWILIO_CREDENTIALS_SECRET_NAME', 'twilio')
    monkeypatch.setenv('VERIFY_SERVICE_SID', 'VA-test')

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


def define_event(session: list) -> dict:
    return {'triggerSource': 'DefineAuthChallenge_Authentication', 'userName': USERNAME, 'request': {'session': session}, 'response': {}}


def custom_challenge(result: bool) -> dict:
    return {'challengeName': 'CUSTOM_CHALLENGE', 'challengeResult': result}


def verify_event(code: str) -> dict:
    return {'triggerSource': 'VerifyAuthChallengeResponse_Authentication', 'userName': USERNAME, 'request': {'challengeAnswer': code}, 'response': {}}


def check_returns(twilio, status: str) -> None:
    twilio.verify.v2.services.return_value.verification_checks.create.return_value = MagicMock(status=status)


def check_raises(twilio, error: Exception) -> None:
    twilio.verify.v2.services.return_value.verification_checks.create.side_effect = error


def test_the_first_step_asks_for_the_code(lambda_function):
    response = lambda_function.lambda_handler(define_event([]), None)['response']

    assert response == {'issueTokens': False, 'failAuthentication': False, 'challengeName': 'CUSTOM_CHALLENGE'}


def test_a_correct_code_issues_tokens(lambda_function):
    response = lambda_function.lambda_handler(define_event([custom_challenge(True)]), None)['response']

    assert response == {'issueTokens': True, 'failAuthentication': False}


def test_a_wrong_code_asks_again(lambda_function):
    response = lambda_function.lambda_handler(define_event([custom_challenge(False)]), None)['response']

    assert response['issueTokens'] is False
    assert response['failAuthentication'] is False
    assert response['challengeName'] == 'CUSTOM_CHALLENGE'


def test_five_wrong_codes_fail_the_login(lambda_function):
    response = lambda_function.lambda_handler(define_event([custom_challenge(False)] * 5), None)['response']

    assert response == {'issueTokens': False, 'failAuthentication': True}


def test_any_other_challenge_type_fails_the_login(lambda_function):
    session = [{'challengeName': 'SRP_A', 'challengeResult': True}]

    response = lambda_function.lambda_handler(define_event(session), None)['response']

    assert response == {'issueTokens': False, 'failAuthentication': True}


def test_creating_the_challenge_says_the_code_comes_by_sms(lambda_function):
    event = {'triggerSource': 'CreateAuthChallenge_Authentication', 'userName': USERNAME, 'request': {}, 'response': {}}

    response = lambda_function.lambda_handler(event, None)['response']

    assert response == {
        'publicChallengeParameters': {'channel': 'sms'},
        'privateChallengeParameters': {'channel': 'sms'},
        'challengeMetadata': 'SMS_CODE',
    }


def test_an_approved_code_is_marked_correct(lambda_function, twilio):
    check_returns(twilio, 'approved')

    response = lambda_function.lambda_handler(verify_event('123456'), None)['response']

    assert response == {'answerCorrect': True}
    twilio.verify.v2.services.assert_called_with('VA-test')
    twilio.verify.v2.services.return_value.verification_checks.create.assert_called_with(to='+12025550123', code='123456')


def test_a_pending_check_is_marked_wrong(lambda_function, twilio):
    check_returns(twilio, 'pending')

    response = lambda_function.lambda_handler(verify_event('000000'), None)['response']

    assert response == {'answerCorrect': False}


def test_a_code_with_no_pending_verification_is_marked_wrong(lambda_function, twilio):
    check_raises(twilio, TwilioRestException(status=404, uri='/VerificationCheck', msg='Not found', code=20404))

    response = lambda_function.lambda_handler(verify_event('000000'), None)['response']

    assert response == {'answerCorrect': False}
    assert lambda_function.emitted_metrics == []


def test_too_many_checks_is_marked_wrong(lambda_function, twilio):
    check_raises(twilio, TwilioRestException(status=429, uri='/VerificationCheck', msg='Max check attempts reached', code=60202))

    response = lambda_function.lambda_handler(verify_event('000000'), None)['response']

    assert response == {'answerCorrect': False}


def test_any_other_twilio_error_fails_and_emits_metrics(lambda_function, twilio):
    check_raises(twilio, TwilioRestException(status=500, uri='/VerificationCheck', msg='Server error', code=20500))

    with pytest.raises(TwilioRestException):
        lambda_function.lambda_handler(verify_event('123456'), None)

    assert lambda_function.emitted_metrics == ['APIFailure/TwilioVerificationCheckFailed', 'UnknownFailures/UnhandledException']


def test_an_unknown_trigger_fails_and_emits_a_metric(lambda_function):
    event = {'triggerSource': 'PreSignUp_SignUp', 'userName': USERNAME, 'request': {}, 'response': {}}

    with pytest.raises(ValueError):
        lambda_function.lambda_handler(event, None)

    assert lambda_function.emitted_metrics == ['UnknownFailures/UnhandledException']


def test_warmup_returns_without_checking_a_code(lambda_function, twilio):
    assert lambda_function.lambda_handler({'warmup': True}, None) == {}
    twilio.verify.v2.services.return_value.verification_checks.create.assert_not_called()


class FakeCloudWatch:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, Namespace, MetricData):
        self.metrics += [(Namespace, metric['MetricName'], metric['Dimensions'][0]['Value']) for metric in MetricData]


def test_a_failure_is_counted_by_its_reason_and_for_the_whole_lambda(lambda_function, monkeypatch):
    monkeypatch.setenv('AWS_LAMBDA_FUNCTION_NAME', 'mathpracs-web-app-auth-challenge')
    module = importlib.reload(lambda_function)
    module.cloudwatch_client = FakeCloudWatch()

    module.emit_metric('UnknownFailures', 'UnhandledException')

    assert module.cloudwatch_client.metrics == [
        ('MathPracs/WebApp', 'UnknownFailures', 'UnhandledException'),
        ('MathPracs/WebApp', 'Failures', 'mathpracs-web-app-auth-challenge'),
    ]
