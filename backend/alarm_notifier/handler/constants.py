ENV_DISCORD_SECRETS_ARN = 'DISCORD_SECRETS_ARN'

SECRET_KEY_DISCORD_BOT_TOKEN = 'bot_token'
SECRET_KEY_DISCORD_WEB_APP_ALARMS_CHANNEL_ID = 'web_app_alarms_channel_id'

DISCORD_API_BASE = "https://discord.com/api/v10"
LAMBDA_LOG_GROUP_PREFIX = "/aws/lambda/"
LAMBDA_NAMES_BY_ALARM_NAME = {
    "mathpracs-web-app-number-locked": "mathpracs-web-app-verify-login-code",
    "mathpracs-web-app-code-rejected-spike": "mathpracs-web-app-verify-login-code",
    "mathpracs-web-app-turnstile-rejected-spike": "mathpracs-web-app-send-login-code",
    "mathpracs-web-app-cancel-session-lambda-errors": "mathpracs-web-app-cancel-session",
}
REGION = "us-east-1"

AWS_SERVICE_SECRETSMANAGER = 'secretsmanager'
