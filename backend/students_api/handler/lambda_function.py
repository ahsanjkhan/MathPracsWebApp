import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Union
from urllib.parse import unquote

import boto3
from aws_lambda_powertools.event_handler import APIGatewayRestResolver
from aws_lambda_powertools.event_handler.exceptions import BadRequestError, NotFoundError, UnauthorizedError
from aws_lambda_typing import context as lambda_context
from boto3.dynamodb.types import TypeDeserializer

from .constants import *

METRICS_NAMESPACE = "MathPracs/WebApp"
FAILURES_METRIC_NAME = "Failures"
cloudwatch_client = boto3.client('cloudwatch')
dynamodb_client = boto3.client(AWS_SERVICE_DYNAMODB)
ssm_client = boto3.client(AWS_SERVICE_SSM)
dynamodb_deserializer = TypeDeserializer()
student_reads_executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL_STUDENT_READS)

app = APIGatewayRestResolver()


def emit_metric(metric_name: str, reason: str) -> None:
    try:
        cloudwatch_client.put_metric_data(
            Namespace=METRICS_NAMESPACE,
            MetricData=[
                {
                    'MetricName': metric_name,
                    'Dimensions': [{'Name': 'Reason', 'Value': reason}],
                    'Value': 1,
                    'Unit': 'Count'
                },
                {
                    'MetricName': FAILURES_METRIC_NAME,
                    'Dimensions': [{'Name': 'FunctionName', 'Value': os.environ['AWS_LAMBDA_FUNCTION_NAME']}],
                    'Value': 1,
                    'Unit': 'Count'
                }
            ]
        )
    except Exception as e:
        print(f"Failed to emit metric {metric_name}/{reason}: {e}")


def lambda_handler(event: Dict[str, Union[str, int, float, bool, None]], context: lambda_context.Context) -> Dict[str, Union[str, int, Dict[str, str]]]:
    try:
        if event.get(EVENT_KEY_WARMUP):
            warm_up()
            return {}

        return app.resolve(event, context)

    except Exception as e:
        print(f"Error: {str(e)}")
        emit_metric("UnknownFailures", "UnhandledException")
        return build_response(HTTP_STATUS_SERVER_ERROR, MESSAGE_UNKNOWN_ERROR)


@app.get(ROUTE_STUDENTS)
def list_students() -> Dict[str, List[Dict[str, Union[str, float, None, List[Dict[str, Union[str, bool]]]]]]]:
    username = get_username()
    linked_students = get_linked_students(username)
    payment_doc_urls = get_payment_doc_urls({student_metadata.get(DYNAMODB_KEY_PAYMENT_COLLECTED_BY) for student_metadata in linked_students})

    students = [student for student in student_reads_executor.map(lambda student_metadata: build_student_summary(student_metadata, payment_doc_urls), linked_students) if student]
    attach_tutor_names([session for student in students for session in student[RESPONSE_KEY_UPCOMING_SESSIONS]])
    print(f"Listed {len(students)} student(s)")
    return {RESPONSE_KEY_PHONE_NUMBER: f'+{username}', RESPONSE_KEY_STUDENTS: sorted(students, key=student_sort_key)}


@app.get(ROUTE_UPCOMING_SESSIONS)
def list_upcoming_sessions(student_name: str) -> Dict[str, Union[Optional[str], List[Dict[str, Union[str, bool]]]]]:
    student_name = unquote(student_name)
    limit = parse_limit(app.current_event.get_query_string_value(QUERY_PARAM_LIMIT))

    student_metadata = find_linked_student(student_name)

    student_timezone = student_metadata.get(DYNAMODB_KEY_STUDENT_TIMEZONE)
    student = get_student(student_name)
    sessions = get_upcoming_sessions(student_name, student_timezone, student, limit)
    attach_tutor_names(sessions)

    print(f"Listed {len(sessions)} upcoming session(s)")
    return {
        RESPONSE_KEY_PHONE_NUMBER: f'+{get_username()}',
        RESPONSE_KEY_TIMEZONE: student_timezone,
        RESPONSE_KEY_DOC_URL: get_doc_url(student),
        RESPONSE_KEY_LATE_CANCELLATIONS_REMAINING: get_late_cancellations_remaining(student_metadata),
        RESPONSE_KEY_SESSIONS: sessions,
    }


@app.get(ROUTE_SESSION_HISTORY)
def list_session_history(student_name: str) -> Dict[str, Union[Optional[str], List[Dict[str, Optional[str]]]]]:
    student_name = unquote(student_name)
    student_metadata = find_linked_student(student_name)

    student_timezone = student_metadata.get(DYNAMODB_KEY_STUDENT_TIMEZONE)
    if not student_timezone:
        print(f"Unknown timezone for student {student_name}")
        return {RESPONSE_KEY_TIMEZONE: None, RESPONSE_KEY_SESSIONS: []}

    if not get_student(student_name):
        print(f"Student not found in StudentsV2: {student_name}")
        return {RESPONSE_KEY_TIMEZONE: student_timezone, RESPONSE_KEY_SESSIONS: []}

    index_name = os.environ.get(ENV_SESSIONS_SUMMARY_UTC_START_INDEX_NAME)
    now_utc = datetime.now(timezone.utc).isoformat(timespec='seconds')
    summary_kinds = {
        SESSION_SUMMARY_FORMAT.format(student_name=student_name): SESSION_KIND_REGULAR,
        DEMO_SESSION_SUMMARY_FORMAT.format(student_name=student_name): SESSION_KIND_DEMO,
        NO_SHOW_SESSION_SUMMARY_FORMAT.format(student_name=student_name): SESSION_KIND_NO_SHOW,
    }

    try:
        past_sessions = []
        for summary in summary_kinds:
            past_sessions.extend(query_past_sessions(index_name, summary, now_utc))
    except Exception as e:
        print(f"Failed to query sessions index: {e}")
        emit_metric("SessionsDDB", "QueryException")
        raise

    completed_sessions = sorted(
        (session for session in past_sessions if session.get(DYNAMODB_KEY_UTC_END) and session[DYNAMODB_KEY_UTC_END] <= now_utc),
        key=lambda session: session[DYNAMODB_KEY_UTC_START],
        reverse=True
    )
    sessions = [{
        RESPONSE_KEY_UTC_START: session[DYNAMODB_KEY_UTC_START],
        RESPONSE_KEY_UTC_END: session[DYNAMODB_KEY_UTC_END],
        RESPONSE_KEY_KIND: summary_kinds[session[DYNAMODB_KEY_SUMMARY]],
        RESPONSE_KEY_TUTOR_ID: session.get(DYNAMODB_KEY_TUTOR_ID),
    } for session in completed_sessions]
    attach_tutor_names(sessions)

    print(f"Listed {len(sessions)} past session(s)")
    return {RESPONSE_KEY_TIMEZONE: student_timezone, RESPONSE_KEY_SESSIONS: sessions}


@app.get(ROUTE_PAYMENTS)
def list_payments(student_name: str) -> Dict[str, Union[str, float, List[Dict[str, Union[str, float]]]]]:
    student_name = unquote(student_name)
    student_metadata = find_linked_student(student_name)

    student = get_student(student_name)
    if not student:
        print(f"Payments requested for a student not in StudentsV2: {student_name}")
        raise NotFoundError(MESSAGE_STUDENT_NOT_FOUND)

    try:
        transactions = query_transactions(student_name)
    except Exception as e:
        print(f"Failed to query transactions: {e}")
        emit_metric("TransactionsDDB", "QueryTransactionsException")
        raise

    entries = []
    for transaction in sorted(transactions, key=lambda item: item[DYNAMODB_KEY_TIMESTAMP], reverse=True):
        transaction_type = transaction.get(DYNAMODB_KEY_TRANSACTION_TYPE)
        amount = float(transaction.get(DYNAMODB_KEY_AMOUNT, 0))
        reason = transaction.get(DYNAMODB_KEY_REASON)
        entry_reason = reason if reason in ENTRY_REASONS else ENTRY_REASON_BALANCE_ADJUSTMENT
        if transaction_type == TRANSACTION_TYPE_DEBIT and reason == TRANSACTION_REASON_WEEKLY_CHARGE:
            week_start, week_end = get_billed_week_range(transaction[DYNAMODB_KEY_TIMESTAMP])
            entries.append({RESPONSE_KEY_TYPE: ENTRY_TYPE_CHARGE, RESPONSE_KEY_REASON: entry_reason, RESPONSE_KEY_AMOUNT: amount, RESPONSE_KEY_WEEK_START: week_start, RESPONSE_KEY_WEEK_END: week_end})
        elif transaction_type == TRANSACTION_TYPE_DEBIT:
            entries.append({RESPONSE_KEY_TYPE: ENTRY_TYPE_CHARGE, RESPONSE_KEY_REASON: entry_reason, RESPONSE_KEY_AMOUNT: amount, RESPONSE_KEY_TIMESTAMP: transaction[DYNAMODB_KEY_TIMESTAMP]})
        elif transaction_type == TRANSACTION_TYPE_CREDIT:
            entries.append({RESPONSE_KEY_TYPE: ENTRY_TYPE_PAYMENT, RESPONSE_KEY_REASON: entry_reason, RESPONSE_KEY_AMOUNT: amount, RESPONSE_KEY_TIMESTAMP: transaction[DYNAMODB_KEY_TIMESTAMP]})

    print(f"Listed {len(entries)} charge and payment entries")
    return {
        RESPONSE_KEY_TIMEZONE: student_metadata.get(DYNAMODB_KEY_STUDENT_TIMEZONE) or BILLING_TIMEZONE,
        RESPONSE_KEY_BALANCE: float(student.get(DYNAMODB_KEY_BALANCE, 0)),
        RESPONSE_KEY_PAYMENT_DOC_URL: get_payment_doc_url(student_metadata.get(DYNAMODB_KEY_PAYMENT_COLLECTED_BY)),
        RESPONSE_KEY_ENTRIES: entries,
    }


def find_linked_student(student_name: str) -> Dict:
    student_metadata = next((item for item in get_linked_students(get_username()) if item[DYNAMODB_KEY_STUDENT_NAME] == student_name), None)
    if not student_metadata:
        print("Student data requested for a student not linked to this phone number")
        raise NotFoundError(MESSAGE_STUDENT_NOT_FOUND)
    return student_metadata


def get_billed_week_range(charge_timestamp: str) -> tuple:
    charge_date = datetime.fromisoformat(charge_timestamp).astimezone(timezone.utc).date()
    days_since_sunday = (charge_date.weekday() + 1) % 7
    week_start = charge_date - timedelta(days=days_since_sunday + 7)
    week_end = week_start + timedelta(days=6)
    return week_start.isoformat(), week_end.isoformat()


def build_student_summary(student_metadata: Dict, payment_doc_urls: Dict[str, Optional[str]]) -> Optional[Dict[str, Union[str, float, None, List[Dict[str, Union[str, bool]]]]]]:
    student_name = student_metadata[DYNAMODB_KEY_STUDENT_NAME]
    student = get_student(student_name)
    if not student:
        print(f"Student not found in StudentsV2: {student_name}")
        return None

    student_timezone = student_metadata.get(DYNAMODB_KEY_STUDENT_TIMEZONE)
    return {
        RESPONSE_KEY_STUDENT_NAME: student_name,
        RESPONSE_KEY_BALANCE: float(student.get(DYNAMODB_KEY_BALANCE, 0)),
        RESPONSE_KEY_TIMEZONE: student_timezone,
        RESPONSE_KEY_DOC_URL: get_doc_url(student),
        RESPONSE_KEY_PAYMENT_DOC_URL: payment_doc_urls.get(student_metadata.get(DYNAMODB_KEY_PAYMENT_COLLECTED_BY)),
        RESPONSE_KEY_LATE_CANCELLATIONS_REMAINING: get_late_cancellations_remaining(student_metadata),
        RESPONSE_KEY_UPCOMING_SESSIONS: get_upcoming_sessions(student_name, student_timezone, student, STUDENT_LIST_UPCOMING_SESSIONS_LIMIT),
    }


def get_upcoming_sessions(student_name: str, student_timezone: Optional[str], student: Optional[Dict], limit: Optional[int]) -> List[Dict[str, Union[str, bool]]]:
    if not student_timezone:
        print(f"Unknown timezone for student {student_name}")
        return []

    if not student:
        print(f"Student not found in StudentsV2: {student_name}")
        return []

    index_name = os.environ.get(ENV_SESSIONS_SUMMARY_UTC_START_INDEX_NAME)
    now_utc = datetime.now(timezone.utc).isoformat(timespec='seconds')
    demo_summary = DEMO_SESSION_SUMMARY_FORMAT.format(student_name=student_name)
    cancelled_session_ids = get_cancelled_session_ids(student_name)

    try:
        sessions = []
        for summary in (SESSION_SUMMARY_FORMAT.format(student_name=student_name), demo_summary):
            sessions.extend(query_upcoming_sessions(index_name, summary, now_utc, limit, cancelled_session_ids))
    except Exception as e:
        print(f"Failed to query sessions index: {e}")
        emit_metric("SessionsDDB", "QueryException")
        raise

    sessions = sorted(sessions, key=lambda session: session[DYNAMODB_KEY_UTC_START])
    if limit:
        sessions = sessions[:limit]

    return [{
        RESPONSE_KEY_SESSION_ID: session[DYNAMODB_KEY_SESSION_ID],
        RESPONSE_KEY_UTC_START: session[DYNAMODB_KEY_UTC_START],
        RESPONSE_KEY_UTC_END: session[DYNAMODB_KEY_UTC_END],
        RESPONSE_KEY_IS_DEMO: session[DYNAMODB_KEY_SUMMARY] == demo_summary,
        RESPONSE_KEY_TUTOR_ID: session.get(DYNAMODB_KEY_TUTOR_ID),
    } for session in sessions]


def get_late_cancellations_remaining(student_metadata: Dict) -> int:
    return max(0, MAX_LATE_CANCELLATIONS - int(student_metadata.get(DYNAMODB_KEY_LATE_CANCELLATIONS_USED, 0)))


def get_cancelled_session_ids(student_name: str) -> set:
    query_arguments = {
        'TableName': os.environ.get(ENV_SESSION_CANCELLATIONS_TABLE_NAME),
        'KeyConditionExpression': '#studentName = :studentName',
        'ProjectionExpression': '#sessionId',
        'ExpressionAttributeNames': {'#studentName': DYNAMODB_KEY_STUDENT_NAME, '#sessionId': DYNAMODB_KEY_SESSION_ID},
        'ExpressionAttributeValues': {':studentName': {DYNAMODB_TYPE_STRING: student_name}},
    }
    try:
        return {item[DYNAMODB_KEY_SESSION_ID] for item in query_all_items(query_arguments)}
    except Exception as e:
        print(f"Failed to query session cancellations: {e}")
        emit_metric("SessionCancellationsDDB", "QueryException")
        raise


def student_sort_key(student: Dict) -> tuple:
    upcoming_sessions = student[RESPONSE_KEY_UPCOMING_SESSIONS]
    if upcoming_sessions:
        return (0, upcoming_sessions[0][RESPONSE_KEY_UTC_START], student[RESPONSE_KEY_STUDENT_NAME])
    return (1, '', student[RESPONSE_KEY_STUDENT_NAME])


def attach_tutor_names(sessions: List[Dict]) -> None:
    tutor_ids = sorted({session[RESPONSE_KEY_TUTOR_ID] for session in sessions if session.get(RESPONSE_KEY_TUTOR_ID)})
    tutor_names = dict(zip(tutor_ids, student_reads_executor.map(get_tutor_name, tutor_ids)))
    for session in sessions:
        session[RESPONSE_KEY_TUTOR_NAME] = tutor_names.get(session.pop(RESPONSE_KEY_TUTOR_ID, None))


def get_tutor_name(tutor_id: str) -> Optional[str]:
    try:
        item = dynamodb_client.get_item(
            TableName=os.environ.get(ENV_TUTORS_TABLE_NAME),
            Key={DYNAMODB_KEY_TUTOR_ID: {DYNAMODB_TYPE_STRING: tutor_id}},
            ProjectionExpression='#tutorId, #tutorName',
            ExpressionAttributeNames={'#tutorId': DYNAMODB_KEY_TUTOR_ID, '#tutorName': DYNAMODB_KEY_TUTOR_NAME}
        ).get('Item')
    except Exception as e:
        print(f"Failed to read tutor from TutorsV2: {e}")
        emit_metric("TutorInfoDDB", "GetTutorException")
        raise
    return deserialize_item(item).get(DYNAMODB_KEY_TUTOR_NAME) if item else None


def deserialize_item(item: Dict) -> Dict:
    return {key: dynamodb_deserializer.deserialize(value) for key, value in item.items()}


def get_username() -> str:
    claims = app.current_event.request_context.authorizer.claims or {}
    username = claims.get(CLAIM_KEY_COGNITO_USERNAME)
    if not username:
        print("Request has no Cognito username claim")
        raise UnauthorizedError(MESSAGE_UNAUTHORIZED)
    return username


def get_linked_students(username: str) -> List[Dict]:
    try:
        students_metadata = scan_all_items_from_db(os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME))
    except Exception as e:
        print(f"Failed to scan students metadata table: {e}")
        emit_metric("StudentInfoDDB", "MetadataScanException")
        raise
    return [student for student in students_metadata if username in student.get(DYNAMODB_KEY_PHONE_NUMBERS, {})]


def get_student(student_name: str) -> Optional[Dict]:
    try:
        item = dynamodb_client.get_item(
            TableName=os.environ.get(ENV_STUDENTS_TABLE_NAME),
            Key={DYNAMODB_KEY_STUDENT_NAME: {DYNAMODB_TYPE_STRING: student_name}}
        ).get('Item')
        return deserialize_item(item) if item else None
    except Exception as e:
        print(f"Failed to read student from StudentsV2: {e}")
        emit_metric("StudentInfoDDB", "GetStudentException")
        raise


def get_doc_url(student: Optional[Dict]) -> Optional[str]:
    doc_url = (student or {}).get(DYNAMODB_KEY_DOC_URL)
    if isinstance(doc_url, str) and doc_url.startswith(GOOGLE_DOC_URL_PREFIX):
        return doc_url
    return None


def get_payment_doc_urls(collectors: set) -> Dict[str, Optional[str]]:
    return {collector: get_payment_doc_url(collector) for collector in collectors if collector}


def get_payment_doc_url(collector: Optional[str]) -> Optional[str]:
    if not isinstance(collector, str) or not collector:
        return None
    try:
        doc_url = ssm_client.get_parameter(Name=f"{os.environ.get(ENV_PAYMENT_DOC_URL_PARAMETER_PREFIX)}{collector}")['Parameter']['Value']
    except ssm_client.exceptions.ParameterNotFound:
        print(f"No payment doc parameter for collector {collector}")
        return None
    except Exception as e:
        print(f"Failed to read payment doc parameter: {e}")
        emit_metric("PaymentDocSSM", "GetParameterException")
        return None
    if doc_url.startswith(GOOGLE_DOC_URL_PREFIX):
        return doc_url
    print(f"Payment doc parameter for collector {collector} is not a Google Doc link")
    return None


def parse_limit(raw_limit: Optional[str]) -> Optional[int]:
    if raw_limit is None:
        return None
    if not raw_limit.isascii() or not raw_limit.isdigit() or len(raw_limit) > MAX_SESSIONS_LIMIT_DIGITS or not MIN_SESSIONS_LIMIT <= int(raw_limit) <= MAX_SESSIONS_LIMIT:
        raise BadRequestError(MESSAGE_INVALID_LIMIT)
    return int(raw_limit)


def query_upcoming_sessions(index_name: str, summary: str, now_utc: str, limit: Optional[int], excluded_session_ids: frozenset = frozenset()) -> List[Dict]:
    query_arguments = {
        'TableName': os.environ.get(ENV_SESSIONS_TABLE_NAME),
        'IndexName': index_name,
        'KeyConditionExpression': '#summary = :summary AND #utcStart >= :now',
        'ExpressionAttributeNames': {'#summary': DYNAMODB_KEY_SUMMARY, '#utcStart': DYNAMODB_KEY_UTC_START},
        'ExpressionAttributeValues': {':summary': {DYNAMODB_TYPE_STRING: summary}, ':now': {DYNAMODB_TYPE_STRING: now_utc}},
        'ScanIndexForward': True,
    }
    if limit:
        query_arguments['Limit'] = limit

    sessions = []
    response = dynamodb_client.query(**query_arguments)
    sessions.extend(item for item in map(deserialize_item, response.get('Items', [])) if item.get(DYNAMODB_KEY_UTC_END) and item[DYNAMODB_KEY_SESSION_ID] not in excluded_session_ids)

    while 'LastEvaluatedKey' in response and not (limit and len(sessions) >= limit):
        response = dynamodb_client.query(ExclusiveStartKey=response['LastEvaluatedKey'], **query_arguments)
        sessions.extend(item for item in map(deserialize_item, response.get('Items', [])) if item.get(DYNAMODB_KEY_UTC_END) and item[DYNAMODB_KEY_SESSION_ID] not in excluded_session_ids)

    return sessions


def query_past_sessions(index_name: str, summary: str, now_utc: str) -> List[Dict]:
    query_arguments = {
        'TableName': os.environ.get(ENV_SESSIONS_TABLE_NAME),
        'IndexName': index_name,
        'KeyConditionExpression': '#summary = :summary AND #utcStart < :now',
        'ExpressionAttributeNames': {'#summary': DYNAMODB_KEY_SUMMARY, '#utcStart': DYNAMODB_KEY_UTC_START},
        'ExpressionAttributeValues': {':summary': {DYNAMODB_TYPE_STRING: summary}, ':now': {DYNAMODB_TYPE_STRING: now_utc}},
    }
    return query_all_items(query_arguments)


def query_transactions(student_name: str) -> List[Dict]:
    query_arguments = {
        'TableName': os.environ.get(ENV_TRANSACTIONS_TABLE_NAME),
        'KeyConditionExpression': '#studentName = :studentName',
        'ProjectionExpression': '#transactionType, #amount, #timestamp, #reason',
        'Select': 'SPECIFIC_ATTRIBUTES',
        'ExpressionAttributeNames': {
            '#studentName': DYNAMODB_KEY_STUDENT_NAME,
            '#transactionType': DYNAMODB_KEY_TRANSACTION_TYPE,
            '#amount': DYNAMODB_KEY_AMOUNT,
            '#timestamp': DYNAMODB_KEY_TIMESTAMP,
            '#reason': DYNAMODB_KEY_REASON,
        },
        'ExpressionAttributeValues': {':studentName': {DYNAMODB_TYPE_STRING: student_name}},
    }
    return query_all_items(query_arguments)


def query_all_items(query_arguments: Dict) -> List[Dict]:
    items = []
    response = dynamodb_client.query(**query_arguments)
    items.extend(response.get('Items', []))

    while 'LastEvaluatedKey' in response:
        response = dynamodb_client.query(ExclusiveStartKey=response['LastEvaluatedKey'], **query_arguments)
        items.extend(response.get('Items', []))

    return [deserialize_item(item) for item in items]


def scan_all_items_from_db(table_name: str) -> List[Dict]:
    db_items = []
    response = dynamodb_client.scan(TableName=table_name)
    db_items.extend(response.get('Items', []))

    while 'LastEvaluatedKey' in response:
        response = dynamodb_client.scan(TableName=table_name, ExclusiveStartKey=response['LastEvaluatedKey'])
        db_items.extend(response.get('Items', []))

    return [deserialize_item(item) for item in db_items]


def build_response(status_code: int, message: str) -> Dict[str, Union[str, int, Dict[str, str]]]:
    return {
        'statusCode': status_code,
        'headers': {'Content-Type': 'application/json'},
        'body': json.dumps({RESPONSE_KEY_MESSAGE: message})
    }


def warm_up() -> None:
    try:
        dynamodb_client.scan(TableName=os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME), Limit=1)
        dynamodb_client.get_item(
            TableName=os.environ.get(ENV_STUDENTS_TABLE_NAME),
            Key={DYNAMODB_KEY_STUDENT_NAME: {DYNAMODB_TYPE_STRING: WARMUP_STUDENT_NAME}}
        )
        query_upcoming_sessions(os.environ.get(ENV_SESSIONS_SUMMARY_UTC_START_INDEX_NAME), WARMUP_STUDENT_NAME, WARMUP_STUDENT_NAME, 1)
        get_tutor_name(WARMUP_STUDENT_NAME)
        query_transactions(WARMUP_STUDENT_NAME)
        get_cancelled_session_ids(WARMUP_STUDENT_NAME)
        student_reads_executor.submit(deserialize_item, {}).result()
    except Exception as e:
        print(f"Warm-up failed: {e}")
