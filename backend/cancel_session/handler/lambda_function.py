import json
import os
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Union
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import boto3
import httpx
import humanize
from aws_lambda_powertools.event_handler import APIGatewayRestResolver, Response, content_types
from aws_lambda_powertools.event_handler.exceptions import BadRequestError, NotFoundError, UnauthorizedError
from aws_lambda_typing import context as lambda_context
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from tenacity import RetryCallState, retry, retry_if_exception, stop_after_attempt, wait_exponential
from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

from .constants import *

METRICS_NAMESPACE = "MathPracs/WebApp"
FAILURES_METRIC_NAME = "Failures"
cloudwatch_client = boto3.client('cloudwatch')
dynamodb_client = boto3.client(AWS_SERVICE_DYNAMODB)
secretsmanager_client = boto3.client(AWS_SERVICE_SECRETSMANAGER)
dynamodb_deserializer = TypeDeserializer()
dynamodb_serializer = TypeSerializer()

app = APIGatewayRestResolver()


class AlreadyCancelledError(Exception):
    pass


class CourtesyCountChangedError(Exception):
    pass


class CalendarEventGoneError(Exception):
    pass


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
        return {
            'statusCode': HTTP_STATUS_SERVER_ERROR,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({RESPONSE_KEY_MESSAGE: MESSAGE_UNKNOWN_ERROR})
        }


@app.post(ROUTE_CANCEL_SESSION)
def cancel_session(student_name: str, session_id: str) -> Response:
    student_name = unquote(student_name)
    session_id = unquote(session_id)
    username = get_username()
    expected_case = parse_expected_case(app.current_event.body)

    student_metadata = find_linked_student(username, student_name)
    student_timezone = student_metadata.get(DYNAMODB_KEY_STUDENT_TIMEZONE)
    if not student_timezone:
        print(f"Unknown timezone for student {student_name}")
        raise NotFoundError(MESSAGE_SESSION_NOT_FOUND)

    session = find_upcoming_session(student_name, session_id)
    if not session:
        print("Cancel requested for a session that is not upcoming")
        raise NotFoundError(MESSAGE_SESSION_NOT_FOUND)

    if get_cancellation(student_name, session_id):
        print("Cancel requested for a session that was already cancelled")
        return build_response(HTTP_STATUS_GONE, {RESPONSE_KEY_MESSAGE: MESSAGE_ALREADY_CANCELLED})

    late_cancellations_used = int(student_metadata.get(DYNAMODB_KEY_LATE_CANCELLATIONS_USED, 0))
    cancellation_case = get_cancellation_case(session, student_name, late_cancellations_used)
    if cancellation_case != expected_case:
        print(f"Cancellation case changed from {expected_case} to {cancellation_case}")
        return build_case_changed_response(cancellation_case, late_cancellations_used)

    tutor = get_tutor(session[DYNAMODB_KEY_TUTOR_ID])
    calendar_id = tutor.get(DYNAMODB_KEY_CALENDAR_ID)
    if not calendar_id:
        print(f"No calendar ID for tutor {session[DYNAMODB_KEY_TUTOR_ID]}")
        emit_metric("TutorInfoDDB", "NoCalendarId")
        raise RuntimeError("Tutor has no calendar ID")

    courtesy_number = late_cancellations_used + 1 if cancellation_case == CASE_COURTESY else None
    cancellation = {
        DYNAMODB_KEY_STUDENT_NAME: student_name,
        DYNAMODB_KEY_SESSION_ID: session_id,
        DYNAMODB_KEY_TUTOR_ID: session[DYNAMODB_KEY_TUTOR_ID],
        DYNAMODB_KEY_SUMMARY: session[DYNAMODB_KEY_SUMMARY],
        DYNAMODB_KEY_UTC_START: session[DYNAMODB_KEY_UTC_START],
        DYNAMODB_KEY_CASE: cancellation_case,
        DYNAMODB_KEY_CANCELLED_BY: username,
        DYNAMODB_KEY_CANCELLED_AT: datetime.now(timezone.utc).isoformat(timespec='seconds'),
    }
    if courtesy_number:
        cancellation[DYNAMODB_KEY_COURTESY_NUMBER] = courtesy_number

    try:
        lock_cancellation(cancellation, late_cancellations_used)
    except AlreadyCancelledError:
        print("Session was cancelled by another request")
        return build_response(HTTP_STATUS_GONE, {RESPONSE_KEY_MESSAGE: MESSAGE_ALREADY_CANCELLED})
    except CourtesyCountChangedError:
        print("Courtesy cancellation count changed before it could be used")
        current_used = get_late_cancellations_used(student_name)
        return build_case_changed_response(get_cancellation_case(session, student_name, current_used), current_used)

    try:
        change_calendar_event(calendar_id, session_id, cancellation_case, student_name)
    except CalendarEventGoneError:
        print("Calendar event no longer exists")
        unlock_cancellation(cancellation, late_cancellations_used)
        raise NotFoundError(MESSAGE_SESSION_NOT_FOUND)
    except Exception as e:
        print(f"Failed to change the calendar event: {e}")
        emit_metric("GoogleCalendar", "CancelEventException")
        unlock_cancellation(cancellation, late_cancellations_used)
        raise

    print(f"Cancelled a session ({cancellation_case})")
    start_utc = datetime.fromisoformat(session[DYNAMODB_KEY_UTC_START])
    end_utc = datetime.fromisoformat(session[DYNAMODB_KEY_UTC_END])
    notify_tutor(tutor, student_name, session[DYNAMODB_KEY_SUMMARY], start_utc, end_utc, cancellation_case, courtesy_number, is_demo_session(session, student_name))
    text_parents(student_metadata, session[DYNAMODB_KEY_SUMMARY], start_utc.astimezone(ZoneInfo(student_timezone)), end_utc.astimezone(ZoneInfo(student_timezone)), cancellation_case, courtesy_number)

    late_cancellations_used = courtesy_number or late_cancellations_used
    return build_response(HTTP_STATUS_OK, {
        RESPONSE_KEY_MESSAGE: MESSAGE_SESSION_CANCELLED,
        RESPONSE_KEY_CASE: cancellation_case,
        RESPONSE_KEY_LATE_CANCELLATIONS_REMAINING: get_late_cancellations_remaining(late_cancellations_used),
    })


def parse_expected_case(body: Optional[str]) -> str:
    try:
        expected_case = json.loads(body or '{}').get(BODY_KEY_CASE)
    except (ValueError, AttributeError):
        raise BadRequestError(MESSAGE_INVALID_CASE)
    if expected_case not in CASES:
        raise BadRequestError(MESSAGE_INVALID_CASE)
    return expected_case


def is_demo_session(session: Dict, student_name: str) -> bool:
    return session[DYNAMODB_KEY_SUMMARY] == SESSION_SUMMARY_FORMAT.format(student_name=student_name, suffix=DEMO_SESSION_NAME_SUFFIX)


def get_cancellation_case(session: Dict, student_name: str, late_cancellations_used: int) -> str:
    if is_demo_session(session, student_name):
        return CASE_FREE
    if datetime.fromisoformat(session[DYNAMODB_KEY_UTC_START]) - datetime.now(timezone.utc) >= timedelta(seconds=FREE_CANCELLATION_NOTICE_SECONDS):
        return CASE_FREE
    if late_cancellations_used < MAX_LATE_CANCELLATIONS:
        return CASE_COURTESY
    return CASE_FEE


def get_late_cancellations_remaining(late_cancellations_used: int) -> int:
    return max(0, MAX_LATE_CANCELLATIONS - late_cancellations_used)


def build_case_changed_response(cancellation_case: str, late_cancellations_used: int) -> Response:
    return build_response(HTTP_STATUS_CONFLICT, {
        RESPONSE_KEY_MESSAGE: MESSAGE_CASE_CHANGED,
        RESPONSE_KEY_CASE: cancellation_case,
        RESPONSE_KEY_LATE_CANCELLATIONS_REMAINING: get_late_cancellations_remaining(late_cancellations_used),
    })


def get_username() -> str:
    claims = app.current_event.request_context.authorizer.claims or {}
    username = claims.get(CLAIM_KEY_COGNITO_USERNAME)
    if not username:
        print("Request has no Cognito username claim")
        raise UnauthorizedError(MESSAGE_UNAUTHORIZED)
    return username


def find_linked_student(username: str, student_name: str) -> Dict:
    try:
        students_metadata = scan_all_items_from_db(os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME))
    except Exception as e:
        print(f"Failed to scan students metadata table: {e}")
        emit_metric("StudentInfoDDB", "MetadataScanException")
        raise
    student_metadata = next((item for item in students_metadata if item[DYNAMODB_KEY_STUDENT_NAME] == student_name and username in item.get(DYNAMODB_KEY_PHONE_NUMBERS, {})), None)
    if not student_metadata:
        print("Cancel requested for a student not linked to this phone number")
        raise NotFoundError(MESSAGE_SESSION_NOT_FOUND)
    return student_metadata


def get_late_cancellations_used(student_name: str) -> int:
    try:
        item = dynamodb_client.get_item(
            TableName=os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME),
            Key={DYNAMODB_KEY_STUDENT_NAME: {DYNAMODB_TYPE_STRING: student_name}},
            ProjectionExpression='#used',
            ExpressionAttributeNames={'#used': DYNAMODB_KEY_LATE_CANCELLATIONS_USED},
            ConsistentRead=True
        ).get('Item', {})
    except Exception as e:
        print(f"Failed to read the courtesy cancellation count: {e}")
        emit_metric("StudentInfoDDB", "GetLateCancellationsException")
        raise
    return int(deserialize_item(item).get(DYNAMODB_KEY_LATE_CANCELLATIONS_USED, 0))


def find_upcoming_session(student_name: str, session_id: str) -> Optional[Dict]:
    now_utc = datetime.now(timezone.utc).isoformat(timespec='seconds')
    try:
        for suffix in VALID_SESSION_NAME_SUFFIXES:
            for session in query_upcoming_sessions(SESSION_SUMMARY_FORMAT.format(student_name=student_name, suffix=suffix), session_id, now_utc):
                if session.get(DYNAMODB_KEY_UTC_END):
                    return session
    except Exception as e:
        print(f"Failed to query sessions index: {e}")
        emit_metric("SessionsDDB", "QueryException")
        raise
    return None


def query_upcoming_sessions(summary: str, session_id: str, now_utc: str) -> List[Dict]:
    query_arguments = {
        'TableName': os.environ.get(ENV_SESSIONS_TABLE_NAME),
        'IndexName': os.environ.get(ENV_SESSIONS_SUMMARY_UTC_START_INDEX_NAME),
        'KeyConditionExpression': '#summary = :summary AND #utcStart > :now',
        'FilterExpression': '#sessionId = :sessionId',
        'ExpressionAttributeNames': {'#summary': DYNAMODB_KEY_SUMMARY, '#utcStart': DYNAMODB_KEY_UTC_START, '#sessionId': DYNAMODB_KEY_SESSION_ID},
        'ExpressionAttributeValues': {
            ':summary': {DYNAMODB_TYPE_STRING: summary},
            ':now': {DYNAMODB_TYPE_STRING: now_utc},
            ':sessionId': {DYNAMODB_TYPE_STRING: session_id},
        },
    }
    items = []
    response = dynamodb_client.query(**query_arguments)
    items.extend(response.get('Items', []))

    while 'LastEvaluatedKey' in response:
        response = dynamodb_client.query(ExclusiveStartKey=response['LastEvaluatedKey'], **query_arguments)
        items.extend(response.get('Items', []))

    return [deserialize_item(item) for item in items]


def get_cancellation(student_name: str, session_id: str) -> Optional[Dict]:
    try:
        item = dynamodb_client.get_item(
            TableName=os.environ.get(ENV_SESSION_CANCELLATIONS_TABLE_NAME),
            Key={DYNAMODB_KEY_STUDENT_NAME: {DYNAMODB_TYPE_STRING: student_name}, DYNAMODB_KEY_SESSION_ID: {DYNAMODB_TYPE_STRING: session_id}},
            ConsistentRead=True
        ).get('Item')
    except Exception as e:
        print(f"Failed to read session cancellations: {e}")
        emit_metric("SessionCancellationsDDB", "GetCancellationException")
        raise
    return deserialize_item(item) if item else None


def get_tutor(tutor_id: str) -> Dict:
    try:
        item = dynamodb_client.get_item(
            TableName=os.environ.get(ENV_TUTORS_TABLE_NAME),
            Key={DYNAMODB_KEY_TUTOR_ID: {DYNAMODB_TYPE_STRING: tutor_id}},
            ProjectionExpression='#tutorId, #tutorName, #calendarId, #channelId',
            ExpressionAttributeNames={
                '#tutorId': DYNAMODB_KEY_TUTOR_ID,
                '#tutorName': DYNAMODB_KEY_TUTOR_NAME,
                '#calendarId': DYNAMODB_KEY_CALENDAR_ID,
                '#channelId': DYNAMODB_KEY_DISCORD_CHANNEL_ID,
            }
        ).get('Item')
    except Exception as e:
        print(f"Failed to read tutor from TutorsV2: {e}")
        emit_metric("TutorInfoDDB", "GetTutorException")
        raise
    return deserialize_item(item) if item else {}


def build_lock_put(cancellation: Dict) -> Dict:
    return {
        'TableName': os.environ.get(ENV_SESSION_CANCELLATIONS_TABLE_NAME),
        'Item': serialize_item(cancellation),
        'ConditionExpression': 'attribute_not_exists(#sessionId)',
        'ExpressionAttributeNames': {'#sessionId': DYNAMODB_KEY_SESSION_ID},
    }


def build_courtesy_count_update(student_name: str, current_used: int, new_used: int) -> Dict:
    condition = '#used = :current' if current_used else 'attribute_not_exists(#used) OR #used = :current'
    return {
        'TableName': os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME),
        'Key': {DYNAMODB_KEY_STUDENT_NAME: {DYNAMODB_TYPE_STRING: student_name}},
        'UpdateExpression': 'SET #used = :new',
        'ConditionExpression': condition,
        'ExpressionAttributeNames': {'#used': DYNAMODB_KEY_LATE_CANCELLATIONS_USED},
        'ExpressionAttributeValues': {':current': {DYNAMODB_TYPE_NUMBER: str(current_used)}, ':new': {DYNAMODB_TYPE_NUMBER: str(new_used)}},
    }


def lock_cancellation(cancellation: Dict, late_cancellations_used: int) -> None:
    lock_put = build_lock_put(cancellation)
    try:
        if cancellation[DYNAMODB_KEY_CASE] != CASE_COURTESY:
            dynamodb_client.put_item(**lock_put)
            return
        dynamodb_client.transact_write_items(TransactItems=[
            {'Put': lock_put},
            {'Update': build_courtesy_count_update(cancellation[DYNAMODB_KEY_STUDENT_NAME], late_cancellations_used, late_cancellations_used + 1)},
        ])
    except dynamodb_client.exceptions.ConditionalCheckFailedException:
        raise AlreadyCancelledError()
    except dynamodb_client.exceptions.TransactionCanceledException as e:
        reasons = [reason.get('Code') for reason in e.response.get('CancellationReasons', [])]
        if len(reasons) > TRANSACTION_LOCK_INDEX and reasons[TRANSACTION_LOCK_INDEX] == TRANSACTION_CONDITION_FAILED:
            raise AlreadyCancelledError()
        if len(reasons) > TRANSACTION_COUNT_INDEX and reasons[TRANSACTION_COUNT_INDEX] == TRANSACTION_CONDITION_FAILED:
            raise CourtesyCountChangedError()
        print(f"Failed to record the cancellation: {reasons}")
        emit_metric("SessionCancellationsDDB", "LockException")
        raise
    except Exception as e:
        print(f"Failed to record the cancellation: {e}")
        emit_metric("SessionCancellationsDDB", "LockException")
        raise


def unlock_cancellation(cancellation: Dict, late_cancellations_used: int) -> None:
    lock_key = {
        DYNAMODB_KEY_STUDENT_NAME: {DYNAMODB_TYPE_STRING: cancellation[DYNAMODB_KEY_STUDENT_NAME]},
        DYNAMODB_KEY_SESSION_ID: {DYNAMODB_TYPE_STRING: cancellation[DYNAMODB_KEY_SESSION_ID]},
    }
    try:
        if cancellation[DYNAMODB_KEY_CASE] != CASE_COURTESY:
            dynamodb_client.delete_item(TableName=os.environ.get(ENV_SESSION_CANCELLATIONS_TABLE_NAME), Key=lock_key)
            return
        dynamodb_client.transact_write_items(TransactItems=[
            {'Delete': {'TableName': os.environ.get(ENV_SESSION_CANCELLATIONS_TABLE_NAME), 'Key': lock_key}},
            {'Update': build_courtesy_count_update(cancellation[DYNAMODB_KEY_STUDENT_NAME], late_cancellations_used + 1, late_cancellations_used)},
        ])
    except Exception as e:
        print(f"Failed to undo the cancellation record: {e}")
        emit_metric("SessionCancellationsDDB", "UnlockException")


def get_google_error_reasons(e: HttpError) -> set:
    try:
        return {error.get('reason') for error in json.loads(e.content)['error']['errors']}
    except (ValueError, KeyError, TypeError, AttributeError):
        return set()


def is_transient_google_error(e: Exception) -> bool:
    if not isinstance(e, HttpError):
        return False
    if e.resp.status in GOOGLE_TRANSIENT_STATUSES:
        return True
    return e.resp.status == GOOGLE_RATE_LIMIT_STATUS and bool(get_google_error_reasons(e) & set(GOOGLE_RATE_LIMIT_REASONS))


def change_calendar_event(calendar_id: str, session_id: str, cancellation_case: str, student_name: str) -> None:
    secrets = get_secrets(os.environ.get(ENV_GOOGLE_CREDENTIALS_SECRET_NAME))
    credentials = Credentials(
        token=None,
        refresh_token=secrets[SECRET_KEY_GOOGLE_REFRESH_TOKEN],
        token_uri=GOOGLE_TOKEN_URI,
        client_id=secrets[SECRET_KEY_GOOGLE_CLIENT_ID],
        client_secret=secrets[SECRET_KEY_GOOGLE_CLIENT_SECRET],
        scopes=GOOGLE_CALENDAR_SCOPES,
    )
    calendar_service = build(GOOGLE_CALENDAR_SERVICE, GOOGLE_CALENDAR_VERSION, credentials=credentials, cache_discovery=False)
    try:
        if cancellation_case == CASE_FEE:
            rename_calendar_event(calendar_service, calendar_id, session_id, SESSION_SUMMARY_FORMAT.format(student_name=student_name, suffix=NO_SHOW_SESSION_NAME_SUFFIX))
        else:
            delete_calendar_event(calendar_service, calendar_id, session_id)
    except HttpError as e:
        if e.resp.status in GOOGLE_EVENT_GONE_STATUSES:
            raise CalendarEventGoneError()
        raise


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10), retry=retry_if_exception(is_transient_google_error), reraise=True)
def delete_calendar_event(calendar_service, calendar_id: str, session_id: str) -> None:
    calendar_service.events().delete(calendarId=calendar_id, eventId=session_id, sendUpdates=GOOGLE_SEND_UPDATES_NONE).execute()


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10), retry=retry_if_exception(is_transient_google_error), reraise=True)
def rename_calendar_event(calendar_service, calendar_id: str, session_id: str, summary: str) -> None:
    calendar_service.events().patch(calendarId=calendar_id, eventId=session_id, body={DYNAMODB_KEY_SUMMARY: summary}, sendUpdates=GOOGLE_SEND_UPDATES_NONE).execute()


def get_tutor_metadata(tutor_id: str) -> Dict:
    item = dynamodb_client.get_item(
        TableName=os.environ.get(ENV_TUTORS_METADATA_TABLE_NAME),
        Key={DYNAMODB_KEY_TUTOR_ID: {DYNAMODB_TYPE_STRING: tutor_id}},
        ProjectionExpression='#tutorId, #tutorTimezone, #discordUserId',
        ExpressionAttributeNames={
            '#tutorId': DYNAMODB_KEY_TUTOR_ID,
            '#tutorTimezone': DYNAMODB_KEY_TUTOR_TIMEZONE,
            '#discordUserId': DYNAMODB_KEY_DISCORD_USER_ID,
        }
    ).get('Item')
    return deserialize_item(item) if item else {}


def format_session_reminders_time(local_time: datetime) -> str:
    return local_time.strftime(SESSION_REMINDERS_TIME_FORMAT).lstrip('0')


def format_tutor_date_time(local_time: datetime) -> str:
    return TUTOR_DATE_TIME_FORMAT.format(date=local_time.strftime(SESSION_REMINDERS_DATE_FORMAT), time=format_session_reminders_time(local_time))


def format_parent_date(local_time: datetime) -> str:
    return PARENT_DATE_FORMAT.format(month=local_time.strftime(PARENT_MONTH_FORMAT), day=humanize.ordinal(local_time.day), year=local_time.year)


def courtesy_remaining_line(courtesy_number: int) -> str:
    remaining = MAX_LATE_CANCELLATIONS - courtesy_number
    if remaining <= 0:
        return PARENT_COURTESY_REMAINING_NONE
    if remaining == 1:
        return PARENT_COURTESY_REMAINING_ONE
    return PARENT_COURTESY_REMAINING_MANY.format(remaining=remaining)


def notify_tutor(tutor: Dict, student_name: str, summary: str, start_utc: datetime, end_utc: datetime, cancellation_case: str, courtesy_number: Optional[int], is_demo: bool) -> None:
    channel_id = tutor.get(DYNAMODB_KEY_DISCORD_CHANNEL_ID)
    if not channel_id:
        print(f"No session reminder discord channel ID for tutor {tutor.get(DYNAMODB_KEY_TUTOR_NAME)}")
        emit_metric("TutorInfoDDB", "NoDiscordChannel")
        return

    try:
        tutor_metadata = get_tutor_metadata(tutor[DYNAMODB_KEY_TUTOR_ID])
    except Exception as e:
        print(f"Failed to read tutor metadata from TutorsMetadataV2: {e}")
        emit_metric("TutorInfoDDB", "GetTutorMetadataException")
        return

    tutor_timezone = tutor_metadata.get(DYNAMODB_KEY_TUTOR_TIMEZONE)
    if not tutor_timezone:
        print(f"Unknown timezone for tutor {tutor.get(DYNAMODB_KEY_TUTOR_NAME)}")
        emit_metric("TutorInfoDDB", "UnknownTimezone")
        return

    discord_user_id = tutor_metadata.get(DYNAMODB_KEY_DISCORD_USER_ID)
    if not discord_user_id:
        print(f"No Discord user ID for tutor {tutor.get(DYNAMODB_KEY_TUTOR_NAME)}, posting without a tag")
        emit_metric("TutorInfoDDB", "NoDiscordUserId")

    if cancellation_case == CASE_COURTESY:
        detail = TUTOR_DETAIL_COURTESY.format(student_name=student_name, number=courtesy_number, maximum=MAX_LATE_CANCELLATIONS)
    elif cancellation_case == CASE_FEE:
        detail = TUTOR_DETAIL_FEE
    elif is_demo:
        detail = TUTOR_DETAIL_DEMO
    else:
        detail = TUTOR_DETAIL_FREE

    try:
        bot_token = get_secrets(os.environ.get(ENV_DISCORD_SECRETS_ARN))[SECRET_KEY_DISCORD_BOT_TOKEN]
        tutor_start = start_utc.astimezone(ZoneInfo(tutor_timezone))
        tutor_end = end_utc.astimezone(ZoneInfo(tutor_timezone))
        message_body = TUTOR_POST.format(
            tag=TUTOR_TAG.format(discord_user_id=discord_user_id) if discord_user_id else '',
            summary=summary,
            start=format_tutor_date_time(tutor_start),
            end=format_tutor_date_time(tutor_end),
            timezone=tutor_start.strftime(SESSION_REMINDERS_TIMEZONE_FORMAT),
            detail=detail,
        )
        send_discord_message(bot_token, channel_id, message_body)
    except Exception as e:
        print(f"Failed to post the cancellation in the tutor's Discord channel: {e}")
        emit_metric("TutorDiscord", "PostException")


def is_transient_discord_error(e: Exception) -> bool:
    return isinstance(e, httpx.HTTPStatusError) and e.response.status_code in DISCORD_TRANSIENT_STATUSES


def wait_for_discord_retry(retry_state: RetryCallState) -> float:
    e = retry_state.outcome.exception()
    if isinstance(e, httpx.HTTPStatusError) and e.response.status_code == DISCORD_RATE_LIMITED_STATUS:
        try:
            return float(e.response.headers[DISCORD_RETRY_AFTER_HEADER])
        except (KeyError, ValueError):
            pass
    return wait_exponential(multiplier=1, min=1, max=10)(retry_state)


@retry(stop=stop_after_attempt(3), wait=wait_for_discord_retry, retry=retry_if_exception(is_transient_discord_error), reraise=True)
def send_discord_message(bot_token: str, channel_id: str, message_body: str) -> None:
    response = httpx.post(
        f"{DISCORD_API_BASE}/channels/{channel_id}/messages",
        headers={"Authorization": f"Bot {bot_token}", "Content-Type": "application/json"},
        json={"content": message_body},
        timeout=DISCORD_TIMEOUT_SECONDS
    )
    response.raise_for_status()


def text_parents(student_metadata: Dict, summary: str, local_start: datetime, local_end: datetime, cancellation_case: str, courtesy_number: Optional[int]) -> None:
    phone_numbers = [phone_number for phone_number, settings in student_metadata.get(DYNAMODB_KEY_PHONE_NUMBERS, {}).items() if isinstance(settings, dict) and settings.get(DYNAMODB_KEY_SESSION_REMINDERS) is True]
    if not phone_numbers:
        print("No phone numbers with session reminders for this student")
        return

    session = PARENT_SESSION_FORMAT.format(
        summary=summary,
        date=format_parent_date(local_start),
        start=format_session_reminders_time(local_start),
        end=format_session_reminders_time(local_end),
        timezone=local_start.strftime(SESSION_REMINDERS_TIMEZONE_FORMAT),
    )
    if cancellation_case == CASE_COURTESY:
        detail = PARENT_DETAIL_COURTESY.format(remaining=courtesy_remaining_line(courtesy_number))
    elif cancellation_case == CASE_FEE:
        detail = PARENT_DETAIL_FEE
    else:
        detail = PARENT_DETAIL_FREE
    message_body = PARENT_TEXT.format(session=session, detail=detail)

    try:
        secrets = get_secrets(os.environ.get(ENV_TWILIO_MESSAGING_CREDENTIALS_SECRET_NAME))
        twilio_client = Client(secrets[SECRET_KEY_TWILIO_API_KEY_SID], secrets[SECRET_KEY_TWILIO_API_KEY_SECRET], secrets[SECRET_KEY_TWILIO_ACCOUNT_SID])
        from_phone_number = secrets[SECRET_KEY_TWILIO_PHONE_NUMBER]
    except Exception as e:
        print(f"Failed to prepare the Twilio client: {e}")
        emit_metric("ParentText", "SendException")
        return

    sent = 0
    for phone_number in phone_numbers:
        try:
            send_text(twilio_client, from_phone_number, f'+{phone_number}', message_body)
            sent += 1
        except Exception as e:
            print(f"Failed to text a parent: {e}")
            emit_metric("ParentText", "SendException")
    print(f"Texted {sent} of {len(phone_numbers)} parent number(s)")


def is_transient_twilio_error(e: Exception) -> bool:
    return isinstance(e, TwilioRestException) and e.status in TWILIO_TRANSIENT_STATUSES


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10), retry=retry_if_exception(is_transient_twilio_error), reraise=True)
def send_text(twilio_client: Client, from_phone_number: str, to_phone_number: str, message_body: str) -> None:
    twilio_client.messages.create(to=to_phone_number, from_=from_phone_number, body=message_body)


def get_secrets(secret_name: str) -> Dict[str, str]:
    response = secretsmanager_client.get_secret_value(SecretId=secret_name)
    return json.loads(response['SecretString'])


def deserialize_item(item: Dict) -> Dict:
    return {key: dynamodb_deserializer.deserialize(value) for key, value in item.items()}


def serialize_item(item: Dict) -> Dict:
    return {key: dynamodb_serializer.serialize(value) for key, value in item.items()}


def scan_all_items_from_db(table_name: str) -> List[Dict]:
    db_items = []
    response = dynamodb_client.scan(TableName=table_name)
    db_items.extend(response.get('Items', []))

    while 'LastEvaluatedKey' in response:
        response = dynamodb_client.scan(TableName=table_name, ExclusiveStartKey=response['LastEvaluatedKey'])
        db_items.extend(response.get('Items', []))

    return [deserialize_item(item) for item in db_items]


def build_response(status_code: int, body: Dict[str, Union[str, int]]) -> Response:
    return Response(status_code=status_code, content_type=content_types.APPLICATION_JSON, body=json.dumps(body))


def warm_up() -> None:
    try:
        get_secrets(os.environ.get(ENV_GOOGLE_CREDENTIALS_SECRET_NAME))
        get_secrets(os.environ.get(ENV_TWILIO_MESSAGING_CREDENTIALS_SECRET_NAME))
        dynamodb_client.scan(TableName=os.environ.get(ENV_STUDENTS_METADATA_TABLE_NAME), Limit=1)
        dynamodb_client.get_item(
            TableName=os.environ.get(ENV_SESSION_CANCELLATIONS_TABLE_NAME),
            Key={DYNAMODB_KEY_STUDENT_NAME: {DYNAMODB_TYPE_STRING: WARMUP_KEY}, DYNAMODB_KEY_SESSION_ID: {DYNAMODB_TYPE_STRING: WARMUP_KEY}}
        )
    except Exception as e:
        print(f"Warm-up failed: {e}")
