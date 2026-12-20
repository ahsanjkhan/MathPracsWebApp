ENV_DISCORD_SECRETS_ARN = 'DISCORD_SECRETS_ARN'

SECRET_KEY_DISCORD_BOT_TOKEN = 'bot_token'
SECRET_KEY_DISCORD_WEB_APP_ALARMS_CHANNEL_ID = 'web_app_alarms_channel_id'

DISCORD_API_BASE = "https://discord.com/api/v10"
LOG_GROUPS = [
    ("Send Login Code", "/aws/lambda/mathpracs-web-app-send-login-code"),
    ("Verify Login Code", "/aws/lambda/mathpracs-web-app-verify-login-code"),
    ("Refresh Login", "/aws/lambda/mathpracs-web-app-refresh-login"),
    ("Logout", "/aws/lambda/mathpracs-web-app-logout"),
    ("Auth Challenge", "/aws/lambda/mathpracs-web-app-auth-challenge"),
    ("Students API", "/aws/lambda/mathpracs-web-app-students-api"),
    ("Cancel Session", "/aws/lambda/mathpracs-web-app-cancel-session"),
    ("Verify Service Setup", "/aws/lambda/mathpracs-web-app-verify-service-setup"),
]
REGION = "us-east-1"

AWS_SERVICE_SECRETSMANAGER = 'secretsmanager'
