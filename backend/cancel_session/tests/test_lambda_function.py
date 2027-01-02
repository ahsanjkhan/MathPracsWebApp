import importlib
import json
from datetime import datetime, timedelta, timezone

import boto3
import httplib2
import httpx
import pytest
from googleapiclient.errors import HttpError
from moto import mock_aws
from tenacity import RetryCallState
from twilio.base.exceptions import TwilioRestException

PHONE_NUMBER = '15555550123'
REMINDER_PHONE_NUMBER = '15555550124'
OTHER_PHONE_NUMBER = '15555550100'
INDEX_NAME = 'summary-utcStart-index'


def iso_utc(delta: timedelta) -> str:
    return (datetime.now(timezone.utc) + delta).isoformat(timespec='seconds')


class FakeRequest:
    def __init__(self, calls: list, call: tuple, error: Exception = None):
        self.calls = calls
        self.call = call
        self.error = error

    def execute(self):
        self.calls.append(self.call)
        if self.error:
            raise self.error
        return {}


class FakeEvents:
    def __init__(self, calendar):
        self.calendar = calendar

    def delete(self, calendarId, eventId, sendUpdates):
        return FakeRequest(self.calendar.calls, ('delete', calendarId, eventId, sendUpdates), self.calendar.error)

    def patch(self, calendarId, eventId, body, sendUpdates):
        return FakeRequest(self.calendar.calls, ('patch', calendarId, eventId, body['summary'], sendUpdates), self.calendar.error)


class FakeCalendar:
    def __init__(self):
        self.calls = []
        self.error = None

    def events(self):
        return FakeEvents(self)


def google_error(status: int) -> HttpError:
    return HttpError(httplib2.Response({'status': status}), b'{}')


@pytest.fixture
def tables():
    return {}


@pytest.fixture
def lambda_function(monkeypatch, tables):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'testing')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'testing')
    monkeypatch.setenv('STUDENTS_METADATA_TABLE_NAME', 'StudentsMetadataV2')
    monkeypatch.setenv('SESSIONS_TABLE_NAME', 'Sessions')
    monkeypatch.setenv('TUTORS_TABLE_NAME', 'TutorsV2')
    monkeypatch.setenv('TUTORS_METADATA_TABLE_NAME', 'TutorsMetadataV2')
    monkeypatch.setenv('SESSION_CANCELLATIONS_TABLE_NAME', 'SessionCancellations')
    monkeypatch.setenv('SESSIONS_SUMMARY_UTC_START_INDEX_NAME', INDEX_NAME)
    monkeypatch.setenv('GOOGLE_CREDENTIALS_SECRET_NAME', 'google')
    monkeypatch.setenv('TWILIO_MESSAGING_CREDENTIALS_SECRET_NAME', 'twilio')
    monkeypatch.setenv('DISCORD_SECRETS_ARN', 'discord')

    with mock_aws():
        dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
        tables['metadata'] = dynamodb.create_table(
            TableName='StudentsMetadataV2',
            KeySchema=[{'AttributeName': 'studentName', 'KeyType': 'HASH'}],
            AttributeDefinitions=[{'AttributeName': 'studentName', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )
        tables['sessions'] = dynamodb.create_table(
            TableName='Sessions',
            KeySchema=[{'AttributeName': 'tutorId', 'KeyType': 'HASH'}, {'AttributeName': 'sessionId', 'KeyType': 'RANGE'}],
            AttributeDefinitions=[
                {'AttributeName': 'tutorId', 'AttributeType': 'S'},
                {'AttributeName': 'sessionId', 'AttributeType': 'S'},
                {'AttributeName': 'summary', 'AttributeType': 'S'},
                {'AttributeName': 'utcStart', 'AttributeType': 'S'},
            ],
            GlobalSecondaryIndexes=[{
                'IndexName': INDEX_NAME,
                'KeySchema': [{'AttributeName': 'summary', 'KeyType': 'HASH'}, {'AttributeName': 'utcStart', 'KeyType': 'RANGE'}],
                'Projection': {'ProjectionType': 'ALL'},
            }],
            BillingMode='PAY_PER_REQUEST',
        )
        tables['tutors'] = dynamodb.create_table(
            TableName='TutorsV2',
            KeySchema=[{'AttributeName': 'tutorId', 'KeyType': 'HASH'}],
            AttributeDefinitions=[{'AttributeName': 'tutorId', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )
        tables['tutors_metadata'] = dynamodb.create_table(
            TableName='TutorsMetadataV2',
            KeySchema=[{'AttributeName': 'tutorId', 'KeyType': 'HASH'}],
            AttributeDefinitions=[{'AttributeName': 'tutorId', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )
        tables['cancellations'] = dynamodb.create_table(
            TableName='SessionCancellations',
            KeySchema=[{'AttributeName': 'studentName', 'KeyType': 'HASH'}, {'AttributeName': 'sessionId', 'KeyType': 'RANGE'}],
            AttributeDefinitions=[{'AttributeName': 'studentName', 'AttributeType': 'S'}, {'AttributeName': 'sessionId', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )

        tables['tutors'].put_item(Item={'tutorId': 'tutor-1', 'tutorName': 'Ibrahim', 'calendarId': 'ibrahim@calendar', 'sessionRemindersDiscordChannelId': 'channel-1', 'balance': 500})
        tables['tutors'].put_item(Item={'tutorId': 'tutor-no-channel', 'tutorName': 'Sara', 'calendarId': 'sara@calendar'})
        tables['tutors'].put_item(Item={'tutorId': 'tutor-no-calendar', 'tutorName': 'Omar'})
        tables['tutors'].put_item(Item={'tutorId': 'tutor-no-timezone', 'tutorName': 'Ali', 'calendarId': 'ali@calendar', 'sessionRemindersDiscordChannelId': 'channel-2'})
        tables['tutors_metadata'].put_item(Item={'tutorId': 'tutor-1', 'tutorName': 'Ibrahim', 'tutorTimezone': 'Asia/Karachi', 'discordUserId': '123456789012345678', 'hourlyRate': 10})
        tables['tutors_metadata'].put_item(Item={'tutorId': 'tutor-no-timezone', 'tutorName': 'Ali'})

        tables['metadata'].put_item(Item={'studentName': 'Isaac SAT', 'studentTimezone': 'America/Chicago', 'phoneNumbers': {PHONE_NUMBER: {'sessionReminders': False}, REMINDER_PHONE_NUMBER: {'sessionReminders': True}}})
        tables['metadata'].put_item(Item={'studentName': 'Other Kid', 'studentTimezone': 'America/Chicago', 'phoneNumbers': {OTHER_PHONE_NUMBER: {'sessionReminders': True}}})
        tables['metadata'].put_item(Item={'studentName': 'No Timezone', 'phoneNumbers': {PHONE_NUMBER: {'sessionReminders': True}}})

        put_session(tables, 'far', 'Isaac SAT Tutoring', timedelta(days=1))
        put_session(tables, 'soon', 'Isaac SAT Tutoring', timedelta(hours=2))
        put_session(tables, 'soon-demo', 'Isaac SAT Tutoring Demo', timedelta(hours=1))
        put_session(tables, 'started', 'Isaac SAT Tutoring', timedelta(minutes=-10))
        put_session(tables, 'no-show', 'Isaac SAT Tutoring (no-show)', timedelta(hours=5))
        put_session(tables, 'proposed', 'Isaac SAT Tutoring (Proposed)', timedelta(hours=5))
        put_session(tables, 'no-end', 'Isaac SAT Tutoring', timedelta(hours=6), has_end=False)
        put_session(tables, 'no-channel', 'Isaac SAT Tutoring', timedelta(days=2), tutor_id='tutor-no-channel')
        put_session(tables, 'no-calendar', 'Isaac SAT Tutoring', timedelta(days=3), tutor_id='tutor-no-calendar')
        put_session(tables, 'no-tutor-timezone', 'Isaac SAT Tutoring', timedelta(days=4), tutor_id='tutor-no-timezone')
        put_session(tables, 'other-far', 'Other Kid Tutoring', timedelta(days=1))
        put_session(tables, 'no-timezone-far', 'No Timezone Tutoring', timedelta(days=1))

        module = importlib.reload(importlib.import_module('handler.lambda_function'))
        module.calendar = FakeCalendar()
        module.discord_posts = []
        module.texts = []
        module.emitted_metrics = []
        monkeypatch.setattr(module, 'get_secrets', lambda secret_name: {
            'google': {'client_id': 'client-id', 'client_secret': 'client-secret', 'refresh_token': 'refresh-token'},
            'twilio': {'twilioAccountSid': 'AC-test', 'twilioApiKeySid': 'SK-test', 'twilioApiKeySecret': 'twilio-secret', 'twilioPhoneNumber': '+15555550999'},
            'discord': {'bot_token': 'bot-token'},
        }[secret_name])
        monkeypatch.setattr(module, 'build', lambda service, version, credentials, cache_discovery: module.calendar)
        monkeypatch.setattr(module, 'send_discord_message', lambda bot_token, channel_id, message_body: module.discord_posts.append((channel_id, message_body)))
        monkeypatch.setattr(module, 'send_text', lambda client, from_phone_number, to_phone_number, message_body: module.texts.append((from_phone_number, to_phone_number, message_body)))
        monkeypatch.setattr(module, 'emit_metric', lambda metric_name, reason: module.emitted_metrics.append(f'{metric_name}/{reason}'))
        yield module


def put_session(tables: dict, session_id: str, summary: str, start_delta: timedelta, has_end: bool = True, tutor_id: str = 'tutor-1') -> None:
    item = {'tutorId': tutor_id, 'sessionId': session_id, 'summary': summary, 'utcStart': iso_utc(start_delta)}
    if has_end:
        item['utcEnd'] = iso_utc(start_delta + timedelta(hours=1))
    tables['sessions'].put_item(Item=item)


def set_late_cancellations_used(tables: dict, used: int) -> None:
    tables['metadata'].update_item(Key={'studentName': 'Isaac SAT'}, UpdateExpression='SET lateCancellationsUsed = :used', ExpressionAttributeValues={':used': used})


def get_late_cancellations_used(tables: dict):
    return tables['metadata'].get_item(Key={'studentName': 'Isaac SAT'})['Item'].get('lateCancellationsUsed')


def get_cancellation(tables: dict, session_id: str, student_name: str = 'Isaac SAT'):
    return tables['cancellations'].get_item(Key={'studentName': student_name, 'sessionId': session_id}).get('Item')


def cancel_event(session_id: str, case='free', student_path_name: str = 'Isaac SAT', username=PHONE_NUMBER, body=None) -> dict:
    path = f'/students/{student_path_name}/sessions/{session_id}/cancel'
    resource = '/students/{studentName}/sessions/{sessionId}/cancel'
    return {
        'resource': resource,
        'path': path,
        'httpMethod': 'POST',
        'headers': {'Content-Type': 'application/json'},
        'multiValueHeaders': {'Content-Type': ['application/json']},
        'queryStringParameters': None,
        'multiValueQueryStringParameters': None,
        'pathParameters': {'studentName': student_path_name, 'sessionId': session_id},
        'requestContext': {
            'resourcePath': resource,
            'httpMethod': 'POST',
            'path': f'/prod{path}',
            'stage': 'prod',
            'requestId': 'test-request',
            'identity': {'sourceIp': '203.0.113.1'},
            'authorizer': {'claims': {'cognito:username': username}} if username else {},
        },
        'body': body if body is not None else json.dumps({'case': case}),
        'isBase64Encoded': False,
    }


def call(lambda_function, event: dict) -> tuple:
    response = lambda_function.lambda_handler(event, None)
    return response['statusCode'], json.loads(response['body'])


def test_cancelling_3_or_more_hours_ahead_is_free_and_deletes_the_calendar_event(lambda_function, tables):
    status, body = call(lambda_function, cancel_event('far', 'free'))

    assert status == 200
    assert body == {'message': 'Session cancelled.', 'case': 'free', 'lateCancellationsRemaining': 3}
    assert lambda_function.calendar.calls == [('delete', 'ibrahim@calendar', 'far', 'none')]
    cancellation = get_cancellation(tables, 'far')
    assert cancellation['case'] == 'free'
    assert cancellation['cancelledBy'] == PHONE_NUMBER
    assert cancellation['tutorId'] == 'tutor-1'
    assert cancellation['summary'] == 'Isaac SAT Tutoring'
    assert 'courtesyNumber' not in cancellation
    assert get_late_cancellations_used(tables) is None
    assert lambda_function.emitted_metrics == []


def test_cancelling_notifies_the_tutor_and_texts_only_the_reminder_numbers(lambda_function):
    status, _ = call(lambda_function, cancel_event('far', 'free'))

    assert status == 200
    assert len(lambda_function.discord_posts) == 1
    channel_id, post = lambda_function.discord_posts[0]
    assert channel_id == 'channel-1'
    assert post.startswith('<@123456789012345678> ❌ Isaac SAT Tutoring from ')
    assert post.endswith(' PKT was cancelled by the student.\n\nThis was a free cancellation because it was cancelled at least 3 hours before the scheduled start time.')
    assert len(lambda_function.texts) == 1
    from_phone_number, to_phone_number, text = lambda_function.texts[0]
    assert from_phone_number == '+15555550999'
    assert to_phone_number == f'+{REMINDER_PHONE_NUMBER}'
    assert text.startswith('Your Isaac SAT Tutoring session with MathPracs on ')
    assert text.endswith(' has been cancelled.\n\nThere is no charge for this cancellation.\n\nVisit https://mathpracs.com/terms-of-service to learn more.')


def test_a_demo_is_free_even_within_3_hours_and_uses_no_courtesy_cancel(lambda_function, tables):
    status, body = call(lambda_function, cancel_event('soon-demo', 'free'))

    assert status == 200
    assert body['case'] == 'free'
    assert lambda_function.calendar.calls == [('delete', 'ibrahim@calendar', 'soon-demo', 'none')]
    assert get_late_cancellations_used(tables) is None
    assert lambda_function.discord_posts[0][1].endswith(' was cancelled by the student.\n\nThis was a free cancellation because demo sessions can be cancelled for free at any time.')
    assert lambda_function.texts[0][2].endswith(' has been cancelled.\n\nThere is no charge for this cancellation.\n\nVisit https://mathpracs.com/terms-of-service to learn more.')


def test_a_late_cancel_with_courtesy_left_is_free_and_uses_one_courtesy_cancel(lambda_function, tables):
    set_late_cancellations_used(tables, 1)

    status, body = call(lambda_function, cancel_event('soon', 'courtesy'))

    assert status == 200
    assert body == {'message': 'Session cancelled.', 'case': 'courtesy', 'lateCancellationsRemaining': 1}
    assert lambda_function.calendar.calls == [('delete', 'ibrahim@calendar', 'soon', 'none')]
    assert get_late_cancellations_used(tables) == 2
    assert get_cancellation(tables, 'soon')['courtesyNumber'] == 2
    assert lambda_function.discord_posts[0][1].endswith(' was cancelled by the student.\n\nThis was a courtesy cancel even though it was cancelled less than 3 hours from the scheduled start time. Isaac SAT has now used up 2 of 3 courtesy cancellations.')
    assert lambda_function.texts[0][2].endswith(' has been cancelled.\n\nThere is no charge for this cancellation as a limited time courtesy. You have 1 more courtesy cancellation available. After that, a fee may apply.\n\nVisit https://mathpracs.com/terms-of-service to learn more.')


def test_the_first_courtesy_cancel_works_without_a_count_on_the_student(lambda_function, tables):
    status, body = call(lambda_function, cancel_event('soon', 'courtesy'))

    assert status == 200
    assert body['lateCancellationsRemaining'] == 2
    assert get_late_cancellations_used(tables) == 1
    assert lambda_function.texts[0][2].endswith('\n\nThere is no charge for this cancellation as a limited time courtesy. You have 2 more courtesy cancellations available. After that, a fee may apply.\n\nVisit https://mathpracs.com/terms-of-service to learn more.')


def test_the_last_courtesy_cancel_says_none_are_left(lambda_function, tables):
    set_late_cancellations_used(tables, 2)

    status, _ = call(lambda_function, cancel_event('soon', 'courtesy'))

    assert status == 200
    assert lambda_function.discord_posts[0][1].endswith(' Isaac SAT has now used up 3 of 3 courtesy cancellations.')
    assert lambda_function.texts[0][2].endswith('\n\nThere is no charge for this cancellation as a limited time courtesy. You have no more courtesy cancellations available. After this, a fee may apply.\n\nVisit https://mathpracs.com/terms-of-service to learn more.')


def test_a_late_cancel_without_courtesy_left_renames_the_event_to_a_no_show(lambda_function, tables):
    set_late_cancellations_used(tables, 3)

    status, body = call(lambda_function, cancel_event('soon', 'fee'))

    assert status == 200
    assert body == {'message': 'Session cancelled.', 'case': 'fee', 'lateCancellationsRemaining': 0}
    assert lambda_function.calendar.calls == [('patch', 'ibrahim@calendar', 'soon', 'Isaac SAT Tutoring (no-show)', 'none')]
    assert get_late_cancellations_used(tables) == 3
    assert get_cancellation(tables, 'soon')['case'] == 'fee'
    assert lambda_function.discord_posts[0][1].endswith(' was cancelled by the student.\n\nThis has been marked as a no-show.')
    assert lambda_function.texts[0][2].endswith(' has been cancelled.\n\nA 50% fee applies since it was cancelled less than 3 hours before the start.\n\nVisit https://mathpracs.com/terms-of-service to learn more.')


def test_a_case_different_from_the_one_shown_changes_nothing_and_returns_the_new_case(lambda_function, tables):
    status, body = call(lambda_function, cancel_event('soon', 'free'))

    assert status == 409
    assert body['case'] == 'courtesy'
    assert body['lateCancellationsRemaining'] == 3
    assert lambda_function.calendar.calls == []
    assert get_cancellation(tables, 'soon') is None
    assert get_late_cancellations_used(tables) is None
    assert lambda_function.texts == []


def test_a_courtesy_count_changed_by_another_request_returns_the_new_case_without_changes(lambda_function, tables, monkeypatch):
    set_late_cancellations_used(tables, 2)
    real_get_cancellation = lambda_function.get_cancellation

    def get_cancellation_while_another_parent_cancels(student_name, session_id):
        set_late_cancellations_used(tables, 3)
        return real_get_cancellation(student_name, session_id)

    monkeypatch.setattr(lambda_function, 'get_cancellation', get_cancellation_while_another_parent_cancels)

    status, body = call(lambda_function, cancel_event('soon', 'courtesy'))

    assert status == 409
    assert body['case'] == 'fee'
    assert body['lateCancellationsRemaining'] == 0
    assert lambda_function.calendar.calls == []
    assert get_cancellation(tables, 'soon') is None
    assert get_late_cancellations_used(tables) == 3


def test_cancelling_the_same_session_twice_returns_410_the_second_time(lambda_function, tables):
    set_late_cancellations_used(tables, 1)
    call(lambda_function, cancel_event('soon', 'courtesy'))

    status, body = call(lambda_function, cancel_event('soon', 'courtesy'))

    assert status == 410
    assert body['message'] == 'This session was already cancelled.'
    assert get_late_cancellations_used(tables) == 2
    assert len(lambda_function.calendar.calls) == 1
    assert len(lambda_function.texts) == 1


def test_a_lock_taken_by_another_request_returns_410_without_using_a_courtesy_cancel(lambda_function, tables, monkeypatch):
    def get_cancellation_while_another_parent_cancels(student_name, session_id):
        tables['cancellations'].put_item(Item={'studentName': student_name, 'sessionId': session_id, 'case': 'courtesy'})
        return None

    monkeypatch.setattr(lambda_function, 'get_cancellation', get_cancellation_while_another_parent_cancels)

    status, _ = call(lambda_function, cancel_event('soon', 'courtesy'))

    assert status == 410
    assert get_late_cancellations_used(tables) is None
    assert lambda_function.calendar.calls == []


def test_a_google_failure_undoes_the_lock_and_the_courtesy_cancel(lambda_function, tables):
    set_late_cancellations_used(tables, 1)
    lambda_function.calendar.error = google_error(403)

    status, _ = call(lambda_function, cancel_event('soon', 'courtesy'))

    assert status == 500
    assert get_cancellation(tables, 'soon') is None
    assert get_late_cancellations_used(tables) == 1
    assert 'GoogleCalendar/CancelEventException' in lambda_function.emitted_metrics
    assert lambda_function.texts == []
    assert lambda_function.discord_posts == []


def test_a_google_failure_on_a_free_cancel_removes_the_lock(lambda_function, tables):
    lambda_function.calendar.error = google_error(403)

    status, _ = call(lambda_function, cancel_event('far', 'free'))

    assert status == 500
    assert get_cancellation(tables, 'far') is None


def test_an_event_already_gone_from_google_returns_404_and_undoes_the_lock(lambda_function, tables):
    lambda_function.calendar.error = google_error(410)

    status, body = call(lambda_function, cancel_event('far', 'free'))

    assert status == 404
    assert body['message'] == 'This session is no longer scheduled.'
    assert get_cancellation(tables, 'far') is None
    assert 'GoogleCalendar/CancelEventException' not in lambda_function.emitted_metrics


def test_a_failed_discord_post_or_text_still_cancels_and_alarms(lambda_function, tables, monkeypatch):
    def fail(*args):
        raise RuntimeError('down')

    monkeypatch.setattr(lambda_function, 'send_discord_message', fail)
    monkeypatch.setattr(lambda_function, 'send_text', fail)

    status, _ = call(lambda_function, cancel_event('far', 'free'))

    assert status == 200
    assert get_cancellation(tables, 'far') is not None
    assert 'TutorDiscord/PostException' in lambda_function.emitted_metrics
    assert 'ParentText/SendException' in lambda_function.emitted_metrics


def test_a_tutor_without_a_discord_channel_still_cancels(lambda_function):
    status, _ = call(lambda_function, cancel_event('no-channel', 'free'))

    assert status == 200
    assert lambda_function.discord_posts == []
    assert 'TutorInfoDDB/NoDiscordChannel' in lambda_function.emitted_metrics
    assert lambda_function.calendar.calls == [('delete', 'sara@calendar', 'no-channel', 'none')]


def test_a_tutor_without_a_calendar_fails_before_anything_changes(lambda_function, tables):
    status, _ = call(lambda_function, cancel_event('no-calendar', 'free'))

    assert status == 500
    assert get_cancellation(tables, 'no-calendar') is None
    assert 'TutorInfoDDB/NoCalendarId' in lambda_function.emitted_metrics


@pytest.mark.parametrize('session_id', ['started', 'no-show', 'proposed', 'no-end', 'missing', 'other-far'])
def test_only_upcoming_regular_and_demo_sessions_of_the_student_can_be_cancelled(lambda_function, tables, session_id):
    status, body = call(lambda_function, cancel_event(session_id, 'free'))

    assert status == 404
    assert body['message'] == 'This session is no longer scheduled.'
    assert lambda_function.calendar.calls == []
    assert get_cancellation(tables, session_id) is None


def test_a_student_not_linked_to_the_phone_returns_404(lambda_function):
    status, _ = call(lambda_function, cancel_event('other-far', 'free', student_path_name='Other Kid'))

    assert status == 404
    assert lambda_function.calendar.calls == []


def test_a_student_without_a_timezone_returns_404(lambda_function):
    status, _ = call(lambda_function, cancel_event('no-timezone-far', 'free', student_path_name='No Timezone'))

    assert status == 404


def test_a_url_encoded_student_name_works(lambda_function):
    status, _ = call(lambda_function, cancel_event('far', 'free', student_path_name='Isaac%20SAT'))

    assert status == 200


@pytest.mark.parametrize('body', ['{}', '{"case": "maybe"}', 'not json', '[]', '{"case": null}'])
def test_an_invalid_case_returns_400(lambda_function, body):
    status, _ = call(lambda_function, cancel_event('far', body=body))

    assert status == 400
    assert lambda_function.calendar.calls == []


def test_a_request_without_a_username_claim_returns_401(lambda_function):
    status, _ = call(lambda_function, cancel_event('far', 'free', username=None))

    assert status == 401


def test_an_unexpected_error_returns_500_and_emits_a_metric(lambda_function, monkeypatch):
    def fail(*args):
        raise RuntimeError('boom')

    monkeypatch.setattr(lambda_function, 'find_linked_student', fail)

    status, body = call(lambda_function, cancel_event('far', 'free'))

    assert status == 500
    assert body == {'message': 'Something went wrong. Please try again later.'}
    assert 'UnknownFailures/UnhandledException' in lambda_function.emitted_metrics


def test_warm_up_only_prepares_and_returns_nothing(lambda_function):
    assert lambda_function.lambda_handler({'warmup': True}, None) == {}
    assert lambda_function.calendar.calls == []


def test_the_parent_text_uses_the_students_timezone(lambda_function):
    call(lambda_function, cancel_event('far', 'free'))

    text = lambda_function.texts[0][2]
    assert 'CST' in text or 'CDT' in text


def test_a_tutor_without_a_discord_user_id_gets_an_untagged_post_and_alarms(lambda_function, tables):
    tables['tutors_metadata'].put_item(Item={'tutorId': 'tutor-1', 'tutorName': 'Ibrahim', 'tutorTimezone': 'Asia/Karachi'})

    status, _ = call(lambda_function, cancel_event('far', 'free'))

    assert status == 200
    assert lambda_function.discord_posts[0][1].startswith('❌ Isaac SAT Tutoring from ')
    assert 'TutorInfoDDB/NoDiscordUserId' in lambda_function.emitted_metrics


def test_a_tutor_without_a_timezone_gets_no_post_but_the_cancel_still_happens(lambda_function, tables):
    status, _ = call(lambda_function, cancel_event('no-tutor-timezone', 'free'))

    assert status == 200
    assert lambda_function.discord_posts == []
    assert 'TutorInfoDDB/UnknownTimezone' in lambda_function.emitted_metrics
    assert get_cancellation(tables, 'no-tutor-timezone') is not None
    assert len(lambda_function.texts) == 1


def test_the_tutor_post_and_parent_text_use_the_session_reminders_date_and_time_wording(lambda_function, tables):
    tables['sessions'].put_item(Item={'tutorId': 'tutor-1', 'sessionId': 'fixed', 'summary': 'Isaac SAT Tutoring', 'utcStart': '2099-12-05T15:00:00+00:00', 'utcEnd': '2099-12-05T16:30:00+00:00'})

    status, _ = call(lambda_function, cancel_event('fixed', 'free'))

    assert status == 200
    assert lambda_function.discord_posts[0][1] == '<@123456789012345678> ❌ Isaac SAT Tutoring from December 05 2099 @ 8:00 PM to December 05 2099 @ 9:30 PM PKT was cancelled by the student.\n\nThis was a free cancellation because it was cancelled at least 3 hours before the scheduled start time.'
    assert lambda_function.texts[0][2] == 'Your Isaac SAT Tutoring session with MathPracs on December 5th 2099 from 9:00 AM to 10:30 AM CST has been cancelled.\n\nThere is no charge for this cancellation.\n\nVisit https://mathpracs.com/terms-of-service to learn more.'


@pytest.mark.parametrize('day, expected', [(1, 'December 1st 2099'), (2, 'December 2nd 2099'), (3, 'December 3rd 2099'), (4, 'December 4th 2099'), (11, 'December 11th 2099'), (12, 'December 12th 2099'), (13, 'December 13th 2099'), (21, 'December 21st 2099'), (22, 'December 22nd 2099'), (23, 'December 23rd 2099'), (31, 'December 31st 2099')])
def test_the_parent_date_has_an_ordinal_day(lambda_function, day, expected):
    assert lambda_function.format_parent_date(datetime(2099, 12, day)) == expected


@pytest.mark.parametrize('status, body, transient', [
    (429, b'{}', True),
    (500, b'{}', True),
    (403, b'{"error": {"errors": [{"domain": "usageLimits", "reason": "rateLimitExceeded"}], "code": 403}}', True),
    (403, b'{"error": {"errors": [{"domain": "usageLimits", "reason": "userRateLimitExceeded"}], "code": 403}}', True),
    (403, b'{"error": {"errors": [{"domain": "usageLimits", "reason": "quotaExceeded"}], "code": 403}}', False),
    (403, b'{}', False),
    (502, b'{}', False),
    (503, b'{}', False),
    (504, b'{}', False),
    (404, b'{}', False),
])
def test_only_the_documented_google_errors_are_retried(lambda_function, status, body, transient):
    assert lambda_function.is_transient_google_error(HttpError(httplib2.Response({'status': status}), body)) is transient


@pytest.mark.parametrize('status, transient', [(429, True), (503, True), (500, False), (502, False), (504, False), (400, False)])
def test_only_the_documented_twilio_errors_are_retried(lambda_function, status, transient):
    assert lambda_function.is_transient_twilio_error(TwilioRestException(status, 'https://api.twilio.com')) is transient


def discord_error(status: int, headers: dict = None) -> httpx.HTTPStatusError:
    request = httpx.Request('POST', 'https://discord.com/api/v10/channels/channel-1/messages')
    return httpx.HTTPStatusError('error', request=request, response=httpx.Response(status, headers=headers or {}, request=request))


@pytest.mark.parametrize('status, transient', [(429, True), (502, True), (500, False), (503, False), (400, False), (403, False)])
def test_only_the_documented_discord_errors_are_retried(lambda_function, status, transient):
    assert lambda_function.is_transient_discord_error(discord_error(status)) is transient
    assert lambda_function.is_transient_discord_error(httpx.ConnectError('down')) is False


def test_a_discord_rate_limit_waits_for_its_retry_after(lambda_function):
    retry_state = RetryCallState(None, None, (), {})
    retry_state.set_exception((httpx.HTTPStatusError, discord_error(429, {'Retry-After': '2.5'}), None))

    assert lambda_function.wait_for_discord_retry(retry_state) == 2.5


class FakeCloudWatch:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, Namespace, MetricData):
        self.metrics += [(Namespace, metric['MetricName'], metric['Dimensions'][0]['Value']) for metric in MetricData]


def test_a_failure_is_counted_by_its_reason_and_for_the_whole_lambda(lambda_function, monkeypatch):
    monkeypatch.setenv('AWS_LAMBDA_FUNCTION_NAME', 'mathpracs-web-app-cancel-session')
    module = importlib.reload(lambda_function)
    module.cloudwatch_client = FakeCloudWatch()

    module.emit_metric('UnknownFailures', 'UnhandledException')

    assert module.cloudwatch_client.metrics == [
        ('MathPracs/WebApp', 'UnknownFailures', 'UnhandledException'),
        ('MathPracs/WebApp', 'Failures', 'mathpracs-web-app-cancel-session'),
    ]
