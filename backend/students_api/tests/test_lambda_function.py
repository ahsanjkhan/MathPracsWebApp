import importlib
import json
import os
from datetime import datetime, timedelta, timezone

import boto3
import pytest
from moto import mock_aws

PHONE_NUMBER = '15555550123'
OTHER_PHONE_NUMBER = '15555550100'
FRONTEND_ORIGIN = 'https://app.mathpracs.com'
PAYMENT_DOC_URL_PARAMETER_PREFIX = '/mathpracs/payment-doc-url/'
AHSAN_PAYMENT_DOC_URL = 'https://docs.google.com/document/d/ahsan-payments/edit'
INDEX_NAME = 'summary-utcStart-index'


def iso_utc(delta: timedelta) -> str:
    return (datetime.now(timezone.utc) + delta).isoformat(timespec='seconds')


def put_session(sessions_table, session_id: str, summary: str, start_delta: timedelta, has_end: bool = True, tutor_id: str = 'tutor-1') -> None:
    item = {'tutorId': tutor_id, 'sessionId': session_id, 'summary': summary, 'utcStart': iso_utc(start_delta)}
    if has_end:
        item['utcEnd'] = iso_utc(start_delta + timedelta(hours=1))
    sessions_table.put_item(Item=item)


@pytest.fixture
def lambda_function(monkeypatch):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'testing')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'testing')
    monkeypatch.setenv('STUDENTS_METADATA_TABLE_NAME', 'StudentsMetadataV2')
    monkeypatch.setenv('STUDENTS_TABLE_NAME', 'StudentsV2')
    monkeypatch.setenv('SESSIONS_TABLE_NAME', 'Sessions')
    monkeypatch.setenv('TUTORS_TABLE_NAME', 'TutorsV2')
    monkeypatch.setenv('TRANSACTIONS_TABLE_NAME', 'Transactions')
    monkeypatch.setenv('SESSIONS_SUMMARY_UTC_START_INDEX_NAME', INDEX_NAME)
    monkeypatch.setenv('PAYMENT_DOC_URL_PARAMETER_PREFIX', PAYMENT_DOC_URL_PARAMETER_PREFIX)
    monkeypatch.setenv('SESSION_CANCELLATIONS_TABLE_NAME', 'SessionCancellations')

    with mock_aws():
        dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
        metadata_table = dynamodb.create_table(
            TableName='StudentsMetadataV2',
            KeySchema=[{'AttributeName': 'studentName', 'KeyType': 'HASH'}],
            AttributeDefinitions=[{'AttributeName': 'studentName', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )
        students_table = dynamodb.create_table(
            TableName='StudentsV2',
            KeySchema=[{'AttributeName': 'studentName', 'KeyType': 'HASH'}],
            AttributeDefinitions=[{'AttributeName': 'studentName', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )
        sessions_table = dynamodb.create_table(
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

        tutors_table = dynamodb.create_table(
            TableName='TutorsV2',
            KeySchema=[{'AttributeName': 'tutorId', 'KeyType': 'HASH'}],
            AttributeDefinitions=[{'AttributeName': 'tutorId', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )
        transactions_table = dynamodb.create_table(
            TableName='Transactions',
            KeySchema=[{'AttributeName': 'studentName', 'KeyType': 'HASH'}, {'AttributeName': 'transactionKey', 'KeyType': 'RANGE'}],
            AttributeDefinitions=[{'AttributeName': 'studentName', 'AttributeType': 'S'}, {'AttributeName': 'transactionKey', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )
        cancellations_table = dynamodb.create_table(
            TableName='SessionCancellations',
            KeySchema=[{'AttributeName': 'studentName', 'KeyType': 'HASH'}, {'AttributeName': 'sessionId', 'KeyType': 'RANGE'}],
            AttributeDefinitions=[{'AttributeName': 'studentName', 'AttributeType': 'S'}, {'AttributeName': 'sessionId', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST',
        )
        cancellations_table.put_item(Item={'studentName': 'Isaac SAT', 'sessionId': 'cancelled-day2', 'case': 'free'})
        cancellations_table.put_item(Item={'studentName': 'Maya', 'sessionId': 'day1', 'case': 'free'})

        for transaction_type, timestamp, amount, action_by, reason, note in [
            ('DEBIT', '2026-12-06T18:00:03.123456+00:00', 120, 'mathpracs-student-payment-reminder', 'weekly_charge', '2026-11-29 to 2026-12-05: 60.00*2.00 for sessions'),
            ('CREDIT', '2026-12-09T15:30:00+00:00', 120, 'ahsan', 'payment', 'Zelle'),
            ('DEBIT', '2026-12-13T18:00:02+00:00', 90, 'mathpracs-student-payment-reminder', 'weekly_charge', '2026-12-06 to 2026-12-12: 60.00*1.50 for sessions'),
            ('DEBIT', '2026-11-29T18:00:00+00:00', 60, 'mathpracs-student-payment-reminder', 'weekly_charge', '2026-11-22 to 2026-11-28: 60.00*1.00 for sessions'),
        ]:
            transactions_table.put_item(Item={'studentName': 'Isaac SAT', 'transactionKey': f'{transaction_type}#{timestamp}', 'transactionType': transaction_type, 'amount': amount, 'actionBy': action_by, 'timestamp': timestamp, 'reason': reason, 'note': note})
        transactions_table.put_item(Item={'studentName': 'Other Kid', 'transactionKey': 'DEBIT#2026-12-06T18:00:00+00:00', 'transactionType': 'DEBIT', 'amount': 999, 'actionBy': 'mathpracs-student-payment-reminder', 'timestamp': '2026-12-06T18:00:00+00:00'})

        tutors_table.put_item(Item={'tutorId': 'tutor-1', 'tutorName': 'Ibrahim', 'displayName': 'Ibrahim Tutoring Schedule', 'balance': 500})

        ssm = boto3.client('ssm', region_name='us-east-1')
        ssm.put_parameter(Name=f'{PAYMENT_DOC_URL_PARAMETER_PREFIX}ahsan', Value=AHSAN_PAYMENT_DOC_URL, Type='String')
        ssm.put_parameter(Name=f'{PAYMENT_DOC_URL_PARAMETER_PREFIX}muaz', Value='https://example.com/pay-muaz', Type='String')

        metadata_table.put_item(Item={'studentName': 'Isaac SAT', 'studentTimezone': 'America/Chicago', 'paymentCollectedBy': 'ahsan', 'phoneNumbers': {PHONE_NUMBER: {'sessionReminders': False}}})
        metadata_table.put_item(Item={'studentName': 'Maya', 'studentTimezone': 'America/New_York', 'paymentCollectedBy': 'muaz', 'lateCancellationsUsed': 2, 'phoneNumbers': {PHONE_NUMBER: {'sessionReminders': True}}})
        metadata_table.put_item(Item={'studentName': 'No Timezone', 'phoneNumbers': {PHONE_NUMBER: {'sessionReminders': True}}})
        metadata_table.put_item(Item={'studentName': 'Not In Students', 'studentTimezone': 'America/Chicago', 'phoneNumbers': {PHONE_NUMBER: {'sessionReminders': True}}})
        metadata_table.put_item(Item={'studentName': 'Other Kid', 'studentTimezone': 'America/Chicago', 'phoneNumbers': {OTHER_PHONE_NUMBER: {'sessionReminders': True}}})

        students_table.put_item(Item={'studentName': 'Isaac SAT', 'balance': 120, 'docUrl': 'https://docs.google.com/document/d/isaac-doc/edit'})
        students_table.put_item(Item={'studentName': 'Maya', 'balance': 0, 'docUrl': 'javascript:alert(1)'})
        students_table.put_item(Item={'studentName': 'No Timezone', 'balance': 50})
        students_table.put_item(Item={'studentName': 'Other Kid', 'balance': 10})

        put_session(sessions_table, 'past', 'Isaac SAT Tutoring', timedelta(days=-1))
        put_session(sessions_table, 'past-demo', 'Isaac SAT Tutoring Demo', timedelta(days=-3))
        put_session(sessions_table, 'past-no-show', 'Isaac SAT Tutoring (no-show)', timedelta(days=-2))
        put_session(sessions_table, 'past-no-end', 'Isaac SAT Tutoring', timedelta(days=-4), has_end=False)
        put_session(sessions_table, 'past-proposed', 'Isaac SAT Tutoring (Proposed)', timedelta(days=-5))
        put_session(sessions_table, 'in-progress', 'Isaac SAT Tutoring', timedelta(minutes=-30))
        put_session(sessions_table, 'day1', 'Isaac SAT Tutoring', timedelta(days=1))
        put_session(sessions_table, 'cancelled-day2', 'Isaac SAT Tutoring', timedelta(hours=40))
        put_session(sessions_table, 'day2-demo', 'Isaac SAT Tutoring Demo', timedelta(days=2))
        put_session(sessions_table, 'day3', 'Isaac SAT Tutoring', timedelta(days=3))
        put_session(sessions_table, 'day4', 'Isaac SAT Tutoring', timedelta(days=4))
        put_session(sessions_table, 'no-show', 'Isaac SAT Tutoring (no-show)', timedelta(hours=36))
        put_session(sessions_table, 'proposed', 'Isaac SAT Tutoring (Proposed)', timedelta(hours=60))
        put_session(sessions_table, 'lowercase', 'Isaac SAT tutoring', timedelta(hours=12))
        put_session(sessions_table, 'no-end', 'Isaac SAT Tutoring', timedelta(hours=6), has_end=False)
        put_session(sessions_table, 'maya-half-day', 'Maya Tutoring', timedelta(hours=12), tutor_id='tutor-missing')
        put_session(sessions_table, 'no-timezone-day1', 'No Timezone Tutoring', timedelta(days=1))
        put_session(sessions_table, 'other-day1', 'Other Kid Tutoring', timedelta(days=1))

        module = importlib.import_module('handler.lambda_function')
        yield importlib.reload(module)


def api_event(path: str, resource: str, path_parameters=None, query=None, username=PHONE_NUMBER) -> dict:
    return {
        'resource': resource,
        'path': path,
        'httpMethod': 'GET',
        'headers': {'Origin': FRONTEND_ORIGIN},
        'multiValueHeaders': {'Origin': [FRONTEND_ORIGIN]},
        'queryStringParameters': query,
        'multiValueQueryStringParameters': {key: [value] for key, value in query.items()} if query else None,
        'pathParameters': path_parameters,
        'requestContext': {
            'resourcePath': resource,
            'httpMethod': 'GET',
            'path': f'/prod{path}',
            'stage': 'prod',
            'requestId': 'test-request',
            'identity': {'sourceIp': '203.0.113.1'},
            'authorizer': {'claims': {'cognito:username': username}} if username else {},
        },
        'body': None,
        'isBase64Encoded': False,
    }


def students_event(username=PHONE_NUMBER) -> dict:
    return api_event('/students', '/students', username=username)


def upcoming_sessions_event(student_path_name: str, query=None, username=PHONE_NUMBER) -> dict:
    return api_event(
        f'/students/{student_path_name}/sessions/upcoming',
        '/students/{studentName}/sessions/upcoming',
        path_parameters={'studentName': student_path_name},
        query=query,
        username=username,
    )


def call(lambda_function, event: dict) -> tuple:
    response = lambda_function.lambda_handler(event, None)
    return response['statusCode'], json.loads(response['body'])


def test_list_students_returns_linked_students_with_next_session(lambda_function):
    status, body = call(lambda_function, students_event())

    assert status == 200
    assert body['phoneNumber'] == f'+{PHONE_NUMBER}'
    students = {student['studentName']: student for student in body['students']}
    assert [student['studentName'] for student in body['students']] == ['Maya', 'Isaac SAT', 'No Timezone']

    isaac = students['Isaac SAT']
    assert isaac['balance'] == 120
    assert isaac['docUrl'] == 'https://docs.google.com/document/d/isaac-doc/edit'
    assert students['Maya']['docUrl'] is None
    assert students['No Timezone']['docUrl'] is None
    assert isaac['timezone'] == 'America/Chicago'
    assert [session['isDemo'] for session in isaac['upcomingSessions']] == [False]
    starts = [session['utcStart'] for session in isaac['upcomingSessions']]
    assert starts == sorted(starts)
    assert all(start > datetime.now(timezone.utc).isoformat(timespec='seconds') for start in starts)

    assert len(students['Maya']['upcomingSessions']) == 1


def test_list_students_hides_sessions_the_reminders_would_skip(lambda_function):
    status, body = call(lambda_function, students_event())

    assert status == 200
    students = {student['studentName']: student for student in body['students']}
    assert students['No Timezone']['timezone'] is None
    assert students['No Timezone']['upcomingSessions'] == []
    assert 'Not In Students' not in students
    assert 'Other Kid' not in students


def test_list_students_for_an_unlinked_phone_returns_no_students(lambda_function):
    status, body = call(lambda_function, students_event(username='19999999999'))

    assert status == 200
    assert body == {'phoneNumber': '+19999999999', 'students': []}


def test_upcoming_sessions_returns_every_upcoming_session_without_a_limit(lambda_function):
    status, body = call(lambda_function, upcoming_sessions_event('Isaac SAT'))

    assert status == 200
    assert body['timezone'] == 'America/Chicago'
    assert [session['isDemo'] for session in body['sessions']] == [False, True, False, False]


def test_upcoming_sessions_respects_the_limit(lambda_function):
    status, body = call(lambda_function, upcoming_sessions_event('Isaac SAT', query={'limit': '2'}))

    assert status == 200
    assert len(body['sessions']) == 2


def test_upcoming_sessions_accepts_a_url_encoded_student_name(lambda_function):
    status, body = call(lambda_function, upcoming_sessions_event('Isaac%20SAT'))

    assert status == 200
    assert len(body['sessions']) == 4


def test_upcoming_sessions_for_a_student_not_linked_to_the_phone_returns_404(lambda_function):
    status, _ = call(lambda_function, upcoming_sessions_event('Other Kid'))

    assert status == 404


@pytest.mark.parametrize('limit', ['0', '51', 'abc', '-1', '²', '٣', '1' * 5000])
def test_upcoming_sessions_rejects_an_invalid_limit(lambda_function, limit):
    status, _ = call(lambda_function, upcoming_sessions_event('Isaac SAT', query={'limit': limit}))

    assert status == 400


def test_a_request_without_a_username_claim_returns_401(lambda_function):
    status, _ = call(lambda_function, students_event(username=None))

    assert status == 401


def test_routed_responses_have_no_cors_headers_since_the_api_is_served_from_the_same_site(lambda_function):
    response = lambda_function.lambda_handler(students_event(), None)

    headers = {**(response.get('headers') or {}), **(response.get('multiValueHeaders') or {})}
    assert not any(name.lower().startswith('access-control-') for name in headers)


def test_warmup_returns_without_routing(lambda_function):
    assert lambda_function.lambda_handler({'warmup': True}, None) == {}


def test_an_unexpected_error_returns_500(lambda_function, monkeypatch):
    monkeypatch.setenv('STUDENTS_METADATA_TABLE_NAME', 'MissingTable')

    response = lambda_function.lambda_handler(students_event(), None)

    assert response['statusCode'] == 500
    assert response['headers'] == {'Content-Type': 'application/json'}
    assert json.loads(response['body']) == {'message': 'Something went wrong. Please try again later.'}


def test_sessions_include_the_tutor_name_and_nothing_else_about_the_tutor(lambda_function):
    status, body = call(lambda_function, students_event())

    assert status == 200
    students = {student['studentName']: student for student in body['students']}
    assert {session['tutorName'] for session in students['Isaac SAT']['upcomingSessions']} == {'Ibrahim'}
    assert all(set(session) == {'sessionId', 'utcStart', 'utcEnd', 'isDemo', 'tutorName'} for session in students['Isaac SAT']['upcomingSessions'])


def test_a_session_whose_tutor_is_not_found_has_no_tutor_name(lambda_function):
    status, body = call(lambda_function, students_event())

    assert status == 200
    students = {student['studentName']: student for student in body['students']}
    assert students['Maya']['upcomingSessions'][0]['tutorName'] is None


def test_the_upcoming_sessions_route_includes_the_tutor_name(lambda_function):
    status, body = call(lambda_function, upcoming_sessions_event('Isaac SAT'))

    assert status == 200
    assert {session['tutorName'] for session in body['sessions']} == {'Ibrahim'}


def history_event(student_path_name: str, username=PHONE_NUMBER) -> dict:
    return api_event(
        f'/students/{student_path_name}/sessions/history',
        '/students/{studentName}/sessions/history',
        path_parameters={'studentName': student_path_name},
        username=username,
    )


def payments_event(student_path_name: str, username=PHONE_NUMBER) -> dict:
    return api_event(
        f'/students/{student_path_name}/payments',
        '/students/{studentName}/payments',
        path_parameters={'studentName': student_path_name},
        username=username,
    )


def test_history_lists_completed_sessions_newest_first_with_their_kind_and_tutor(lambda_function):
    status, body = call(lambda_function, history_event('Isaac SAT'))

    assert status == 200
    assert body['timezone'] == 'America/Chicago'
    assert [session['kind'] for session in body['sessions']] == ['regular', 'noShow', 'demo']
    assert {session['tutorName'] for session in body['sessions']} == {'Ibrahim'}
    assert all(set(session) == {'utcStart', 'utcEnd', 'kind', 'tutorName'} for session in body['sessions'])


def test_history_is_empty_for_a_student_without_a_timezone(lambda_function):
    status, body = call(lambda_function, history_event('No Timezone'))

    assert status == 200
    assert body == {'timezone': None, 'sessions': []}


def test_history_for_a_student_not_linked_to_the_phone_returns_404(lambda_function):
    status, _ = call(lambda_function, history_event('Other Kid'))

    assert status == 404


def test_payments_list_charges_with_their_billed_week_and_payments_without_who_collected_them(lambda_function):
    status, body = call(lambda_function, payments_event('Isaac SAT'))

    assert status == 200
    assert body['balance'] == 120
    assert body['timezone'] == 'America/Chicago'
    assert body['entries'] == [
        {'type': 'charge', 'reason': 'weekly_charge', 'amount': 90, 'weekStart': '2026-12-06', 'weekEnd': '2026-12-12'},
        {'type': 'payment', 'reason': 'payment', 'amount': 120, 'timestamp': '2026-12-09T15:30:00+00:00'},
        {'type': 'charge', 'reason': 'weekly_charge', 'amount': 120, 'weekStart': '2026-11-29', 'weekEnd': '2026-12-05'},
        {'type': 'charge', 'reason': 'weekly_charge', 'amount': 60, 'weekStart': '2026-11-22', 'weekEnd': '2026-11-28'},
    ]


def test_payments_list_manual_adjustments_with_their_reason_and_never_say_write_off(lambda_function):
    transactions_table = boto3.resource('dynamodb', region_name='us-east-1').Table('Transactions')
    for transaction_type, timestamp, amount, reason in [
        ('CREDIT', '2026-12-14T15:00:00+00:00', 25, 'correction'),
        ('DEBIT', '2026-12-14T16:00:00+00:00', 15, 'correction'),
        ('CREDIT', '2026-12-14T17:00:00+00:00', 5, 'promo'),
        ('CREDIT', '2026-12-14T18:00:00+00:00', 45, 'write_off'),
    ]:
        transactions_table.put_item(Item={'studentName': 'Isaac SAT', 'transactionKey': f'{transaction_type}#{timestamp}', 'transactionType': transaction_type, 'amount': amount, 'actionBy': 'manual-adjustment', 'timestamp': timestamp, 'reason': reason, 'note': 'Student never paid'})

    status, body = call(lambda_function, payments_event('Isaac SAT'))

    assert status == 200
    assert body['entries'][:4] == [
        {'type': 'payment', 'reason': 'balance_adjustment', 'amount': 45, 'timestamp': '2026-12-14T18:00:00+00:00'},
        {'type': 'payment', 'reason': 'promo', 'amount': 5, 'timestamp': '2026-12-14T17:00:00+00:00'},
        {'type': 'charge', 'reason': 'correction', 'amount': 15, 'timestamp': '2026-12-14T16:00:00+00:00'},
        {'type': 'payment', 'reason': 'correction', 'amount': 25, 'timestamp': '2026-12-14T15:00:00+00:00'},
    ]
    assert 'write_off' not in json.dumps(body)


def test_payments_for_a_student_not_linked_to_the_phone_returns_404(lambda_function):
    status, _ = call(lambda_function, payments_event('Other Kid'))

    assert status == 404


def test_payments_for_a_linked_student_missing_from_students_v2_returns_404(lambda_function):
    status, _ = call(lambda_function, payments_event('Not In Students'))

    assert status == 404


def test_payments_fall_back_to_the_billing_timezone_when_the_student_has_none(lambda_function):
    status, body = call(lambda_function, payments_event('No Timezone'))

    assert status == 200
    assert body == {'timezone': 'America/Chicago', 'balance': 50, 'paymentDocUrl': None, 'entries': []}


def test_payments_never_read_or_return_who_collected_a_payment_or_the_note(lambda_function):
    queried_items = []
    original_query_all_items = lambda_function.query_all_items

    def recording_query_all_items(query_arguments):
        items = original_query_all_items(query_arguments)
        queried_items.extend(items)
        return items

    lambda_function.query_all_items = recording_query_all_items
    status, body = call(lambda_function, payments_event('Isaac SAT'))

    assert status == 200
    assert queried_items
    assert all('actionBy' not in item and 'note' not in item for item in queried_items)
    assert 'actionBy' not in json.dumps(body)
    assert 'note' not in json.dumps(body)


def test_upcoming_sessions_include_the_students_google_doc_link_and_the_logged_in_number(lambda_function):
    status, body = call(lambda_function, upcoming_sessions_event('Isaac%20SAT'))

    assert status == 200
    assert body['docUrl'] == 'https://docs.google.com/document/d/isaac-doc/edit'
    assert body['phoneNumber'] == f'+{PHONE_NUMBER}'


def test_list_students_returns_each_collectors_payment_doc_only_when_it_is_a_google_doc(lambda_function):
    status, body = call(lambda_function, students_event())

    assert status == 200
    students = {student['studentName']: student for student in body['students']}
    assert students['Isaac SAT']['paymentDocUrl'] == AHSAN_PAYMENT_DOC_URL
    assert students['Maya']['paymentDocUrl'] is None
    assert students['No Timezone']['paymentDocUrl'] is None


def test_list_students_reads_each_collectors_parameter_once(lambda_function):
    boto3.resource('dynamodb', region_name='us-east-1').Table('StudentsMetadataV2').update_item(
        Key={'studentName': 'Maya'}, UpdateExpression='SET paymentCollectedBy = :collector', ExpressionAttributeValues={':collector': 'ahsan'}
    )
    requested_names = []
    original_get_parameter = lambda_function.ssm_client.get_parameter

    def recording_get_parameter(**kwargs):
        requested_names.append(kwargs['Name'])
        return original_get_parameter(**kwargs)

    lambda_function.ssm_client.get_parameter = recording_get_parameter
    status, body = call(lambda_function, students_event())

    assert status == 200
    assert requested_names == [f'{PAYMENT_DOC_URL_PARAMETER_PREFIX}ahsan']
    assert all(student['paymentDocUrl'] == AHSAN_PAYMENT_DOC_URL for student in body['students'] if student['studentName'] in ('Isaac SAT', 'Maya'))


def test_payments_include_the_collectors_payment_doc(lambda_function):
    status, body = call(lambda_function, payments_event('Isaac SAT'))

    assert status == 200
    assert body['paymentDocUrl'] == AHSAN_PAYMENT_DOC_URL


def test_payment_doc_is_none_when_the_collector_has_no_parameter(lambda_function):
    boto3.resource('dynamodb', region_name='us-east-1').Table('StudentsMetadataV2').update_item(
        Key={'studentName': 'Isaac SAT'}, UpdateExpression='SET paymentCollectedBy = :collector', ExpressionAttributeValues={':collector': 'nobody'}
    )
    emitted = []
    lambda_function.emit_metric = lambda metric_name, reason: emitted.append((metric_name, reason))

    status, body = call(lambda_function, payments_event('Isaac SAT'))

    assert status == 200
    assert body['paymentDocUrl'] is None
    assert emitted == []


def test_payment_doc_read_failure_hides_the_link_and_emits_a_metric(lambda_function):
    def failing_get_parameter(**kwargs):
        raise RuntimeError('SSM is down')

    lambda_function.ssm_client.get_parameter = failing_get_parameter
    emitted = []
    lambda_function.emit_metric = lambda metric_name, reason: emitted.append((metric_name, reason))

    students_status, students_body = call(lambda_function, students_event())
    payments_status, payments_body = call(lambda_function, payments_event('Isaac SAT'))

    assert students_status == 200
    assert all(student['paymentDocUrl'] is None for student in students_body['students'])
    assert payments_status == 200
    assert payments_body['paymentDocUrl'] is None
    assert ('PaymentDocSSM', 'GetParameterException') in emitted


def test_upcoming_sessions_include_their_session_id(lambda_function):
    status, body = call(lambda_function, upcoming_sessions_event('Isaac SAT'))

    assert status == 200
    assert [session['sessionId'] for session in body['sessions']] == ['day1', 'day2-demo', 'day3', 'day4']


def test_cancelled_sessions_are_hidden_and_the_limit_is_still_filled(lambda_function):
    status, body = call(lambda_function, upcoming_sessions_event('Isaac SAT', query={'limit': '2'}))

    assert status == 200
    assert [session['sessionId'] for session in body['sessions']] == ['day1', 'day2-demo']

    _, students_body = call(lambda_function, students_event())
    isaac = next(student for student in students_body['students'] if student['studentName'] == 'Isaac SAT')
    assert [session['sessionId'] for session in isaac['upcomingSessions']] == ['day1']


def test_a_cancellation_of_another_student_does_not_hide_this_students_session(lambda_function):
    _, body = call(lambda_function, upcoming_sessions_event('Isaac SAT'))

    assert 'day1' in [session['sessionId'] for session in body['sessions']]


def test_students_and_upcoming_sessions_return_the_courtesy_cancellations_left(lambda_function):
    _, students_body = call(lambda_function, students_event())
    students = {student['studentName']: student for student in students_body['students']}
    assert students['Isaac SAT']['lateCancellationsRemaining'] == 3
    assert students['Maya']['lateCancellationsRemaining'] == 1

    _, upcoming_body = call(lambda_function, upcoming_sessions_event('Maya'))
    assert upcoming_body['lateCancellationsRemaining'] == 1


class FakeCloudWatch:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, Namespace, MetricData):
        self.metrics += [(Namespace, metric['MetricName'], metric['Dimensions'][0]['Value']) for metric in MetricData]


def test_a_failure_is_counted_by_its_reason_and_for_the_whole_lambda(lambda_function, monkeypatch):
    monkeypatch.setenv('AWS_LAMBDA_FUNCTION_NAME', 'mathpracs-web-app-students-api')
    module = importlib.reload(lambda_function)
    module.cloudwatch_client = FakeCloudWatch()

    module.emit_metric('UnknownFailures', 'UnhandledException')

    assert module.cloudwatch_client.metrics == [
        ('MathPracs/WebApp', 'UnknownFailures', 'UnhandledException'),
        ('MathPracs/WebApp', 'Failures', 'mathpracs-web-app-students-api'),
    ]
