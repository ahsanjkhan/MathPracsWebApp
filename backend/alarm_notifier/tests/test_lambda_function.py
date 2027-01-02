import importlib
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs

import boto3
import httpx
import pytest
from moto import mock_aws

BOT_TOKEN = 'test-bot-token'
CHANNEL_ID = '1234567890'


class FakeResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError('Discord error', request=httpx.Request('POST', 'https://discord.com'), response=httpx.Response(self.status_code))


@pytest.fixture
def posts():
    return []


@pytest.fixture
def lambda_function(monkeypatch, posts):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'testing')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'testing')

    with mock_aws():
        secret = boto3.client('secretsmanager', region_name='us-east-1').create_secret(
            Name='discord',
            SecretString=json.dumps({'bot_token': BOT_TOKEN, 'web_app_alarms_channel_id': CHANNEL_ID}),
        )
        monkeypatch.setenv('DISCORD_SECRETS_ARN', secret['ARN'])
        module = importlib.reload(importlib.import_module('handler.lambda_function'))
        module.post_status_codes = [200]

        def post(url, headers, json, timeout):
            posts.append({'url': url, 'headers': headers, 'json': json, 'timeout': timeout})
            status_code = module.post_status_codes.pop(0) if len(module.post_status_codes) > 1 else module.post_status_codes[0]
            return FakeResponse(status_code)

        monkeypatch.setattr(module.httpx, 'post', post)
        module.send_discord_message.retry.sleep = lambda seconds: None
        yield module


def sns_event(*alarms: dict) -> dict:
    return {'Records': [{'Sns': {'Message': json.dumps(alarm)}} for alarm in alarms]}


def test_an_alarm_is_posted_to_the_web_app_channel_with_links(lambda_function, posts):
    response = lambda_function.lambda_handler(sns_event({'AlarmName': 'mathpracs-web-app-login-security-number-locked', 'StateChangeTime': '2026-12-17T06:00:00.000+0000'}), None)

    assert response == {'statusCode': 200}
    assert len(posts) == 1
    assert posts[0]['url'] == f'https://discord.com/api/v10/channels/{CHANNEL_ID}/messages'
    assert posts[0]['headers'] == {'Authorization': f'Bot {BOT_TOKEN}', 'Content-Type': 'application/json'}
    content = posts[0]['json']['content']
    assert content.startswith('🚨 **WebApp Alarm: mathpracs-web-app-login-security-number-locked**')
    assert 'Time: 2026-12-17T06:00:00.000+0000' in content
    assert '#alarmsV2:alarm/mathpracs-web-app-login-security-number-locked' in content


@pytest.mark.parametrize('alarm_name, lambda_name', [
    ('mathpracs-web-app-students-api', 'mathpracs-web-app-students-api'),
    ('mathpracs-web-app-cancel-session', 'mathpracs-web-app-cancel-session'),
    ('mathpracs-web-app-number-locked', 'mathpracs-web-app-verify-login-code'),
    ('mathpracs-web-app-code-rejected-spike', 'mathpracs-web-app-verify-login-code'),
    ('mathpracs-web-app-turnstile-rejected-spike', 'mathpracs-web-app-send-login-code'),
    ('mathpracs-web-app-cancel-session-lambda-errors', 'mathpracs-web-app-cancel-session'),
])
def test_every_alarm_links_only_the_logs_of_its_own_lambda(lambda_function, posts, alarm_name, lambda_name):
    lambda_function.lambda_handler(sns_event({'AlarmName': alarm_name, 'StateChangeTime': '2026-12-17T06:00:00.000+0000'}), None)

    content = posts[0]['json']['content']
    assert content.count('Logs: ') == 1
    assert f'📋 Logs: https://console.aws.amazon.com/cloudwatch/home?region=us-east-1#logsV2:log-groups/log-group/%2Faws%2Flambda%2F{lambda_name}/log-events?' in content


def test_each_alarm_in_the_event_gets_its_own_message(lambda_function, posts):
    lambda_function.lambda_handler(sns_event({'AlarmName': 'first', 'StateChangeTime': ''}, {'AlarmName': 'second', 'StateChangeTime': ''}), None)

    assert [post['json']['content'].split('\n')[0] for post in posts] == ['🚨 **WebApp Alarm: first**', '🚨 **WebApp Alarm: second**']


def test_an_alarm_without_a_name_is_still_posted(lambda_function, posts):
    lambda_function.lambda_handler(sns_event({}), None)

    assert posts[0]['json']['content'].startswith('🚨 **WebApp Alarm: Unknown**')


def test_alarm_names_are_url_encoded_in_the_link(lambda_function):
    url = lambda_function.build_alarm_url('name with spaces/and#hash')

    assert url.endswith('#alarmsV2:alarm/name%20with%20spaces%2Fand%23hash')


def test_the_logs_link_covers_two_minutes_either_side_of_the_alarm(lambda_function):
    url = lambda_function.build_logs_url('/aws/lambda/mathpracs-web-app-students-api', '2026-12-17T06:00:00.000+0000')

    query = parse_qs(url.split('/log-events?')[1])
    alarm_time = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)
    assert int(query['start'][0]) == int((alarm_time - timedelta(minutes=2)).timestamp() * 1000)
    assert int(query['end'][0]) == int((alarm_time + timedelta(minutes=2)).timestamp() * 1000)


def test_an_unreadable_alarm_time_falls_back_to_now(lambda_function):
    before = datetime.now(timezone.utc)

    url = lambda_function.build_logs_url('/aws/lambda/mathpracs-web-app-students-api', 'not a time')

    start = int(parse_qs(url.split('/log-events?')[1])['start'][0])
    assert abs(start - int((before - timedelta(minutes=2)).timestamp() * 1000)) < 5000


def test_a_failed_post_to_discord_is_retried(lambda_function, posts):
    lambda_function.post_status_codes = [500, 200]

    response = lambda_function.lambda_handler(sns_event({'AlarmName': 'retry-me', 'StateChangeTime': ''}), None)

    assert response == {'statusCode': 200}
    assert len(posts) == 2


def test_discord_failing_three_times_raises(lambda_function, posts):
    lambda_function.post_status_codes = [500]

    with pytest.raises(Exception):
        lambda_function.lambda_handler(sns_event({'AlarmName': 'always-fails', 'StateChangeTime': ''}), None)

    assert len(posts) == 3


def test_an_event_without_records_posts_nothing(lambda_function, posts):
    assert lambda_function.lambda_handler({}, None) == {'statusCode': 200}
    assert posts == []
