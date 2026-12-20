ENV_STUDENTS_METADATA_TABLE_NAME = 'STUDENTS_METADATA_TABLE_NAME'
ENV_SESSIONS_TABLE_NAME = 'SESSIONS_TABLE_NAME'
ENV_TUTORS_TABLE_NAME = 'TUTORS_TABLE_NAME'
ENV_TUTORS_METADATA_TABLE_NAME = 'TUTORS_METADATA_TABLE_NAME'
ENV_SESSION_CANCELLATIONS_TABLE_NAME = 'SESSION_CANCELLATIONS_TABLE_NAME'
ENV_SESSIONS_SUMMARY_UTC_START_INDEX_NAME = 'SESSIONS_SUMMARY_UTC_START_INDEX_NAME'
ENV_GOOGLE_CREDENTIALS_SECRET_NAME = 'GOOGLE_CREDENTIALS_SECRET_NAME'
ENV_TWILIO_MESSAGING_CREDENTIALS_SECRET_NAME = 'TWILIO_MESSAGING_CREDENTIALS_SECRET_NAME'
ENV_DISCORD_SECRETS_ARN = 'DISCORD_SECRETS_ARN'

SECRET_KEY_GOOGLE_CLIENT_ID = 'client_id'
SECRET_KEY_GOOGLE_CLIENT_SECRET = 'client_secret'
SECRET_KEY_GOOGLE_REFRESH_TOKEN = 'refresh_token'
SECRET_KEY_TWILIO_ACCOUNT_SID = 'twilioAccountSid'
SECRET_KEY_TWILIO_API_KEY_SID = 'twilioApiKeySid'
SECRET_KEY_TWILIO_API_KEY_SECRET = 'twilioApiKeySecret'
SECRET_KEY_TWILIO_PHONE_NUMBER = 'twilioPhoneNumber'
SECRET_KEY_DISCORD_BOT_TOKEN = 'bot_token'

EVENT_KEY_WARMUP = 'warmup'
CLAIM_KEY_COGNITO_USERNAME = 'cognito:username'
BODY_KEY_CASE = 'case'

ROUTE_CANCEL_SESSION = '/students/<student_name>/sessions/<session_id>/cancel'

DYNAMODB_TYPE_STRING = 'S'
DYNAMODB_TYPE_NUMBER = 'N'
DYNAMODB_KEY_STUDENT_NAME = 'studentName'
DYNAMODB_KEY_PHONE_NUMBERS = 'phoneNumbers'
DYNAMODB_KEY_SESSION_REMINDERS = 'sessionReminders'
DYNAMODB_KEY_STUDENT_TIMEZONE = 'studentTimezone'
DYNAMODB_KEY_LATE_CANCELLATIONS_USED = 'lateCancellationsUsed'
DYNAMODB_KEY_SESSION_ID = 'sessionId'
DYNAMODB_KEY_TUTOR_ID = 'tutorId'
DYNAMODB_KEY_SUMMARY = 'summary'
DYNAMODB_KEY_UTC_START = 'utcStart'
DYNAMODB_KEY_UTC_END = 'utcEnd'
DYNAMODB_KEY_TUTOR_NAME = 'tutorName'
DYNAMODB_KEY_TUTOR_TIMEZONE = 'tutorTimezone'
DYNAMODB_KEY_CALENDAR_ID = 'calendarId'
DYNAMODB_KEY_DISCORD_CHANNEL_ID = 'sessionRemindersDiscordChannelId'
DYNAMODB_KEY_CASE = 'case'
DYNAMODB_KEY_COURTESY_NUMBER = 'courtesyNumber'
DYNAMODB_KEY_CANCELLED_BY = 'cancelledBy'
DYNAMODB_KEY_CANCELLED_AT = 'cancelledAt'

SESSION_SUMMARY_FORMAT = '{student_name} Tutoring{suffix}'
DEMO_SESSION_NAME_SUFFIX = ' Demo'
NO_SHOW_SESSION_NAME_SUFFIX = ' (no-show)'
VALID_SESSION_NAME_SUFFIXES = ('', DEMO_SESSION_NAME_SUFFIX)

CASE_FREE = 'free'
CASE_COURTESY = 'courtesy'
CASE_FEE = 'fee'
CASES = (CASE_FREE, CASE_COURTESY, CASE_FEE)
FREE_CANCELLATION_NOTICE_SECONDS = 3 * 60 * 60
MAX_LATE_CANCELLATIONS = 3

TRANSACTION_CONDITION_FAILED = 'ConditionalCheckFailed'
TRANSACTION_LOCK_INDEX = 0
TRANSACTION_COUNT_INDEX = 1

GOOGLE_TOKEN_URI = 'https://oauth2.googleapis.com/token'
GOOGLE_CALENDAR_SCOPES = ['https://www.googleapis.com/auth/calendar.events']
GOOGLE_CALENDAR_SERVICE = 'calendar'
GOOGLE_CALENDAR_VERSION = 'v3'
GOOGLE_SEND_UPDATES_NONE = 'none'
GOOGLE_EVENT_GONE_STATUSES = (404, 410)
GOOGLE_TRANSIENT_STATUSES = (429, 500)
GOOGLE_RATE_LIMIT_STATUS = 403
GOOGLE_RATE_LIMIT_REASONS = ('rateLimitExceeded', 'userRateLimitExceeded')

DISCORD_API_BASE = 'https://discord.com/api/v10'
DISCORD_TIMEOUT_SECONDS = 10.0
DISCORD_TRANSIENT_STATUSES = (429, 502)
DISCORD_RATE_LIMITED_STATUS = 429
DISCORD_RETRY_AFTER_HEADER = 'Retry-After'
TWILIO_TRANSIENT_STATUSES = (429, 503)

SESSION_REMINDERS_DATE_FORMAT = '%B %d %Y'
SESSION_REMINDERS_TIME_FORMAT = '%I:%M %p'
SESSION_REMINDERS_TIMEZONE_FORMAT = '%Z'
TUTOR_DATE_TIME_FORMAT = '{date} @ {time}'

PARENT_MONTH_FORMAT = '%B'
PARENT_DATE_FORMAT = '{month} {day}{suffix} {year}'
ORDINAL_SUFFIXES = {1: 'st', 2: 'nd', 3: 'rd'}
ORDINAL_DEFAULT_SUFFIX = 'th'
ORDINAL_TEENS = range(11, 14)
PARENT_SESSION_FORMAT = '{summary} session with MathPracs on {date} from {start} to {end} {timezone}'
PARENT_TEXT = 'Your {session} has been cancelled.\n\n{detail}\n\nVisit https://mathpracs.com/terms-of-service to learn more.'
PARENT_DETAIL_FREE = 'There is no charge for this cancellation.'
PARENT_DETAIL_COURTESY = 'There is no charge for this cancellation as a limited time courtesy. {remaining}'
PARENT_COURTESY_REMAINING_MANY = 'You have {remaining} more courtesy cancellations available. After that, a fee may apply.'
PARENT_COURTESY_REMAINING_ONE = 'You have 1 more courtesy cancellation available. After that, a fee may apply.'
PARENT_COURTESY_REMAINING_NONE = 'You have no more courtesy cancellations available. After this, a fee may apply.'
PARENT_DETAIL_FEE = 'A 50% fee applies since it was cancelled less than 3 hours before the start.'
TUTOR_POST = '❌ {summary} from {start} to {end} {timezone} was cancelled by the student.\n\n{detail}'
TUTOR_DETAIL_FREE = 'This was a free cancellation because it was cancelled at least 3 hours before the scheduled start time.'
TUTOR_DETAIL_DEMO = 'This was a free cancellation because demo sessions can be cancelled for free at any time.'
TUTOR_DETAIL_COURTESY = 'This was a courtesy cancel even though it was cancelled less than 3 hours from the scheduled start time. {student_name} has now used up {number} of {maximum} courtesy cancellations.'
TUTOR_DETAIL_FEE = 'This has been marked as a no-show.'

RESPONSE_KEY_MESSAGE = 'message'
RESPONSE_KEY_CASE = 'case'
RESPONSE_KEY_LATE_CANCELLATIONS_REMAINING = 'lateCancellationsRemaining'

HTTP_STATUS_OK = 200
HTTP_STATUS_CONFLICT = 409
HTTP_STATUS_GONE = 410
HTTP_STATUS_SERVER_ERROR = 500

MESSAGE_UNAUTHORIZED = 'Your session expired. Please log in again.'
MESSAGE_INVALID_CASE = 'Invalid cancellation request.'
MESSAGE_SESSION_NOT_FOUND = 'This session is no longer scheduled.'
MESSAGE_ALREADY_CANCELLED = 'This session was already cancelled.'
MESSAGE_CASE_CHANGED = 'The cancellation terms for this session have changed. Please review them and try again.'
MESSAGE_SESSION_CANCELLED = 'Session cancelled.'
MESSAGE_UNKNOWN_ERROR = 'Something went wrong. Please try again later.'

WARMUP_KEY = 'warmup'

AWS_SERVICE_DYNAMODB = 'dynamodb'
AWS_SERVICE_SECRETSMANAGER = 'secretsmanager'
