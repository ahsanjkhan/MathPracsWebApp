import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Dict, List, Optional, Union
from urllib.parse import unquote

import boto3
from aws_lambda_powertools.event_handler import APIGatewayRestResolver, CORSConfig
from aws_lambda_powertools.event_handler.exceptions import BadRequestError, NotFoundError, UnauthorizedError
from aws_lambda_typing import context as lambda_context
from boto3.dynamodb.conditions import Key

from .constants import *

METRICS_NAMESPACE = "MathPracs/WebApp"
cloudwatch_client = boto3.client('cloudwatch')
thread_local = threading.local()
student_reads_executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL_STUDENT_READS)

app = APIGatewayRestResolver(cors=CORSConfig(allow_origin=os.environ.get(ENV_ALLOWED_ORIGIN, ''), allow_headers=['Authorization']))


def emit_metric(metric_name: str, reason: str) -> None:
    try:
        cloudwatch_client.put_metric_data(
            Namespace=METRICS_NAMESPACE,
            MetricData=[{
                'MetricName': metric_name,
                'Dimensions': [{'Name': 'Reason', 'Value': reason}],
                'Value': 1,
                'Unit': 'Count'
            }]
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
    linked_students = get_linked_students(get_username())

    students = [student for student in student_reads_executor.map(build_student_summary, linked_students) if student]
    print(f"Listed {len(students)} student(s)")
    return {RESPONSE_KEY_STUDENTS: sorted(students, key=lambda student: student[RESPONSE_KEY_STUDENT_NAME])}


@app.get(ROUTE_UPCOMING_SESSIONS)
def list_upcoming_sessions(student_name: str) -> Dict[str, Union[Optional[str], List[Dict[str, Union[str, bool]]]]]:
    student_name = unquote(student_name)
    limit = parse_limit(app.current_event.get_query_string_value(QUERY_PARAM_LIMIT))

    student_metadata = next((item for item in get_linked_students(get_username()) if item[DYNAMODB_KEY_STUDENT_NAME] == student_name), None)
    if not student_metadata:
        print("Upcoming sessions requested for a student not linked to this phone number")
        raise NotFoundError(MESSAGE_STUDENT_NOT_FOUND)

    student_timezone = student_metadata.get(DYNAMODB_KEY_STUDENT_TIMEZONE)
    student = get_student(student_name)
    sessions = get_upcoming_sessions(student_name, student_timezone, student, limit)

    print(f"Listed {len(sessions)} upcoming session(s)")
    return {RESPONSE_KEY_TIMEZONE: student_timezone, RESPONSE_KEY_SESSIONS: sessions}


def build_student_summary(student_metadata: Dict) -> Optional[Dict[str, Union[str, float, None, List[Dict[str, Union[str, bool]]]]]]:
    student_name = student_metadata[DYNAMODB_KEY_STUDENT_NAME]
    student = get_student(student_name)
    if not student:
        print(f"Student not found in StudentsV2: {student_name}")
        emit_metric("StudentInfoDDB", "StudentNotFound")
        return None

    student_timezone = student_metadata.get(DYNAMODB_KEY_STUDENT_TIMEZONE)
    return {
        RESPONSE_KEY_STUDENT_NAME: student_name,
        RESPONSE_KEY_BALANCE: float(student.get(DYNAMODB_KEY_BALANCE, 0)),
        RESPONSE_KEY_TIMEZONE: student_timezone,
        RESPONSE_KEY_UPCOMING_SESSIONS: get_upcoming_sessions(student_name, student_timezone, student, STUDENT_LIST_UPCOMING_SESSIONS_LIMIT),
    }


def get_upcoming_sessions(student_name: str, student_timezone: Optional[str], student: Optional[Dict], limit: Optional[int]) -> List[Dict[str, Union[str, bool]]]:
    if not student_timezone:
        print(f"Unknown timezone for student {student_name}")
        emit_metric("StudentInfoDDB", "UnknownTimezone")
        return []

    if not student:
        print(f"Student not found in StudentsV2: {student_name}")
        emit_metric("StudentInfoDDB", "StudentNotFound")
        return []

    sessions_table = get_dynamodb().Table(os.environ.get(ENV_SESSIONS_TABLE_NAME))
    index_name = os.environ.get(ENV_SESSIONS_SUMMARY_UTC_START_INDEX_NAME)
    now_utc = datetime.now(timezone.utc).isoformat(timespec='seconds')
    demo_summary = DEMO_SESSION_SUMMARY_FORMAT.format(student_name=student_name)

    try:
        sessions = []
        for summary in (SESSION_SUMMARY_FORMAT.format(student_name=student_name), demo_summary):
            sessions.extend(query_upcoming_sessions(sessions_table, index_name, summary, now_utc, limit))
    except Exception as e:
        print(f"Failed to query sessions index: {e}")
        emit_metric("SessionsDDB", "QueryException")
        raise

    sessions = sorted((session for session in sessions if session.get(DYNAMODB_KEY_UTC_END)), key=lambda session: session[DYNAMODB_KEY_UTC_START])
    if limit:
        sessions = sessions[:limit]

    return [{
        RESPONSE_KEY_UTC_START: session[DYNAMODB_KEY_UTC_START],
        RESPONSE_KEY_UTC_END: session[DYNAMODB_KEY_UTC_END],
        RESPONSE_KEY_IS_DEMO: session[DYNAMODB_KEY_SUMMARY] == demo_summary,
    } for session in sessions]


def get_dynamodb():
    if not hasattr(thread_local, 'dynamodb'):
        thread_local.dynamodb = boto3.session.Session().resource(AWS_SERVICE_DYNAMODB)
    return thread_local.dynamodb


def get_username() -> str:
    claims = app.current_event.request_context.authorizer.claims or {}
    username = claims.get(CLAIM_KEY_COGNITO_USERNAME)
    if not username:
        print("Request has no Cognito username claim")
        raise UnauthorizedError(MESSAGE_UNAUTHORIZED)
    return username


def get_linked_students(username: str) -> List[Dict]:
    students_metadata_table = get_dynamodb().Table(os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME))
    try:
        students_metadata = scan_all_items_from_db(students_metadata_table)
    except Exception as e:
        print(f"Failed to scan students metadata table: {e}")
        emit_metric("StudentInfoDDB", "MetadataScanException")
        raise
    return [student for student in students_metadata if username in student.get(DYNAMODB_KEY_PHONE_NUMBERS, {})]


def get_student(student_name: str) -> Optional[Dict]:
    try:
        return get_dynamodb().Table(os.environ.get(ENV_STUDENTS_TABLE_NAME)).get_item(Key={DYNAMODB_KEY_STUDENT_NAME: student_name}).get('Item')
    except Exception as e:
        print(f"Failed to read student from StudentsV2: {e}")
        emit_metric("StudentInfoDDB", "GetStudentException")
        raise


def parse_limit(raw_limit: Optional[str]) -> Optional[int]:
    if raw_limit is None:
        return None
    if not raw_limit.isdigit() or not MIN_SESSIONS_LIMIT <= int(raw_limit) <= MAX_SESSIONS_LIMIT:
        raise BadRequestError(MESSAGE_INVALID_LIMIT)
    return int(raw_limit)


def query_upcoming_sessions(sessions_table, index_name: str, summary: str, now_utc: str, limit: Optional[int]) -> List[Dict]:
    query_arguments = {
        'IndexName': index_name,
        'KeyConditionExpression': Key(DYNAMODB_KEY_SUMMARY).eq(summary) & Key(DYNAMODB_KEY_UTC_START).gte(now_utc),
        'ScanIndexForward': True,
    }
    if limit:
        query_arguments['Limit'] = limit

    sessions = []
    response = sessions_table.query(**query_arguments)
    sessions.extend(response.get('Items', []))

    while 'LastEvaluatedKey' in response and not (limit and len(sessions) >= limit):
        response = sessions_table.query(ExclusiveStartKey=response['LastEvaluatedKey'], **query_arguments)
        sessions.extend(response.get('Items', []))

    return sessions


def scan_all_items_from_db(table) -> List[Dict]:
    db_items = []
    response = table.scan()
    db_items.extend(response.get('Items', []))

    while 'LastEvaluatedKey' in response:
        response = table.scan(ExclusiveStartKey=response['LastEvaluatedKey'])
        db_items.extend(response.get('Items', []))

    return db_items


def build_response(status_code: int, message: str) -> Dict[str, Union[str, int, Dict[str, str]]]:
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': os.environ.get(ENV_ALLOWED_ORIGIN)
        },
        'body': json.dumps({RESPONSE_KEY_MESSAGE: message})
    }


def warm_up() -> None:
    try:
        get_dynamodb().Table(os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME)).scan(Limit=1)
        student_reads_executor.submit(warm_up_student_reads).result()
    except Exception as e:
        print(f"Warm-up failed: {e}")


def warm_up_student_reads() -> None:
    get_dynamodb().Table(os.environ.get(ENV_STUDENTS_TABLE_NAME)).get_item(Key={DYNAMODB_KEY_STUDENT_NAME: WARMUP_STUDENT_NAME})
    get_dynamodb().Table(os.environ.get(ENV_SESSIONS_TABLE_NAME)).query(
        IndexName=os.environ.get(ENV_SESSIONS_SUMMARY_UTC_START_INDEX_NAME),
        KeyConditionExpression=Key(DYNAMODB_KEY_SUMMARY).eq(WARMUP_STUDENT_NAME),
        Limit=1
    )
