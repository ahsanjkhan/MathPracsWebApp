export const CONFIG_FILE_PATH = '/config.json';
export const API_BASE_PATH = '/api/';
export const LOGGED_IN_STORAGE_KEY = 'mathpracs.loggedIn';
export const LOGGED_IN_STORAGE_VALUE = 'true';
export const LEGACY_AUTH_STORAGE_KEY = 'mathpracs.auth';
export const LOGO_SIMPLE_PATH = '/logo-simple.png';
export const LOGO_DETAILED_PATH = '/logo-detailed.jpg';
export const LOGO_ALT_TEXT = 'MathPracs Tutoring';
export const NAVBAR_HEIGHT = 64;
export const NAVBAR_LOGO_HEIGHT = 48;
export const LOGIN_LOGO_WIDTH = 220;
export const LOGIN_CODE_LENGTH = 6;
export const DEFAULT_COUNTRY = 'US';
export const TURNSTILE_APPEARANCE = 'interaction-only';

export const API_PATH_LOGIN_CODE = 'login/code';
export const API_PATH_LOGIN_VERIFY = 'login/verify';
export const API_PATH_LOGIN_REFRESH = 'login/refresh';
export const API_PATH_LOGOUT = 'logout';
export const API_PATH_STUDENTS = 'students';
export const API_PATH_UPCOMING_SESSIONS = 'sessions/upcoming';
export const API_PATH_SESSION_HISTORY = 'sessions/history';
export const API_PATH_PAYMENTS = 'payments';
export const API_PATH_SESSIONS = 'sessions';
export const API_PATH_CANCEL = 'cancel';

export const STUDENT_TAB_UPCOMING = 'upcoming';
export const STUDENT_TAB_HISTORY = 'history';
export const STUDENT_TAB_PAYMENTS = 'payments';
export const HISTORY_FIRST_MONTH = '2026-01';

export const SESSION_KIND_DEMO = 'demo';
export const SESSION_KIND_NO_SHOW = 'noShow';
export const ENTRY_TYPE_CHARGE = 'charge';
export const ENTRY_REASON_LABELS: Record<string, string> = {
  weekly_charge: 'Weekly charge',
  payment: 'Payment received',
  correction: 'Billing correction',
  promo: 'Promo credit',
  balance_adjustment: 'Balance adjustment',
};

export const CANCELLATION_CASE_FREE = 'free';
export const CANCELLATION_CASE_COURTESY = 'courtesy';
export const CANCELLATION_CASE_FEE = 'fee';
export const FREE_CANCELLATION_HOURS = 3;
export const MAX_LATE_CANCELLATIONS = 3;
export const MILLISECONDS_PER_HOUR = 60 * 60 * 1000;
export const TERMS_OF_SERVICE_URL = 'https://mathpracs.com/terms-of-service';

export const ROUTE_HOME = '/';
export const ROUTE_LOGIN = '/login';
export const ROUTE_STUDENT = '/students/:studentName';
export const ROUTE_STUDENT_TAB = '/students/:studentName/:tab';

export const HTTP_STATUS_UNAUTHORIZED = 401;
export const HTTP_STATUS_NOT_FOUND = 404;
export const HTTP_STATUS_CONFLICT = 409;
export const HTTP_STATUS_GONE = 410;
export const LOCALE = 'en-US';
export const CURRENCY = 'USD';

export const LABEL_DOC_LINK = 'Meeting Info & Homework';
export const LABEL_MAKE_PAYMENT = 'Make payment';
export const LABEL_MANAGE = 'Manage';
export const LABEL_RESCHEDULE = 'Reschedule';
export const MESSAGE_CANCEL_SESSION_HINT = 'Fee may apply. Click to review details on the next screen.';
export const LABEL_COURTESY_CANCELLATIONS_USED = 'Courtesy cancellations used:';
export const LABEL_KEEP_SESSION = 'Keep session';
export const LABEL_CANCEL_SESSION = 'Cancel session';
export const LABEL_CLOSE = 'Close';
export const TITLE_CANCEL_SESSION = 'Cancel this session?';
export const TITLE_MANAGE_SESSION = 'Manage session';

export const MESSAGE_UNKNOWN_ERROR = 'Something went wrong. Please try again later.';
export const MESSAGE_RESCHEDULE_COMING_SOON = 'Coming soon. Message us to reschedule.';
export const MESSAGE_SESSION_CANCELLED = "Session cancelled. You'll receive a confirmation text shortly.";
export const MESSAGE_SESSION_CANCELLED_FEE = "Session cancelled. A 50% fee applies. You'll receive a confirmation text shortly.";
export const NOTICE_FREE = "You can cancel this session free of charge since it's at least 3 hours away.";
export const NOTICE_DEMO = 'Demo sessions can be cancelled free of charge at any time.';
export const NOTICE_COURTESY = 'Since this session starts in less than 3 hours, a 50% fee would normally apply. As a limited-time courtesy, you can cancel it free of charge. After 3 courtesy cancellations, a 50% fee will apply to cancellations made less than 3 hours before the start.';
export const NOTICE_FEE = 'Please note that a 50% fee will apply due to a cancellation less than 3 hours from the scheduled session start time.';
export const NOTICE_TERMS_PREFIX = 'Visit ';
export const NOTICE_TERMS_SUFFIX = ' to learn more.';
export const MESSAGE_PAYMENTS_UPDATE_NOTE = "Charges are added every Sunday for the previous week. Payments appear once we've received them.";

export const ICON_SIZE_SMALL = 14;
export const ICON_SIZE = 18;
export const BALANCE_INFO_POPOVER_WIDTH = 240;
