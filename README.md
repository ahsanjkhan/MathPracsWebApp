### What Is This

This is the implementation of the MathPracs web app, whose infrastructure is defined in the https://github.com/ahsanjkhan/MathPracsWebAppCDK repository.

The purpose of this web app is to let parents and students enrolled in tutoring with MathPracs log in and see upcoming sessions, session history, and balances.

You can learn more about MathPracs at https://mathpracs.com

### How Does It Work

The `frontend/` folder is a React app built with Vite and Mantine, themed to match https://mathpracs.com. It has the login page (phone number and a Cloudflare Turnstile bot check, then the texted code) and, once logged in, a page showing the logged-in phone number with a Log out button.

The CodePipeline defined in MathPracsWebAppCDK builds the frontend and deploys it to an AWS S3 Bucket served by AWS CloudFront, along with a `config.json` containing that stage's API URL and Cloudflare Turnstile site key.

The `backend/` folder contains the AWS Lambda Functions:

1. `verify_service_setup` - CDK custom resource handler that creates, updates and deletes the Twilio Verify Service during deployment, including its per-phone-number daily rate limit.
2. `auth_challenge` - AWS Cognito trigger for all three custom login steps, chosen by the event's `triggerSource`: decide the next step (ask for the code, issue tokens, or fail after 5 wrong codes), prepare the code challenge (Twilio Verify has already texted the code), and check the entered code with Twilio Verify.
3. `send_login_code` - `POST /login/code`. Checks the Cloudflare Turnstile token with Cloudflare first (no code is sent if the check fails or Cloudflare can't be reached), then checks the phone number against the StudentsMetadataV2 DynamoDB table and, if registered and not locked, asks Twilio Verify to text a login code.
4. `verify_login_code` - `POST /login/verify`. Counts the attempt in the login attempts DynamoDB table first (a phone number locks after 5 incorrect codes in a row; a successful login resets the count), creates the Cognito user on first login, then runs the Cognito custom login with the entered code and returns the login tokens.
5. `refresh_login` - `POST /login/refresh`. Exchanges the 14-day refresh token for new 1-hour tokens.
6. `logout` - `POST /logout`. Revokes the refresh token.

`auth_challenge`, `send_login_code` and `verify_login_code` are invoked every minute with a `{"warmup": true}` event. On that event they only run their setup (read secrets, including the Turnstile secret for `send_login_code`, prepare the Twilio client, a 1-item DynamoDB read, and for `verify_login_code` a Cognito lookup of a non-existent `warmup` user) so real logins find them warm; they never send or check codes or write to any table.

`verify_service_setup`, `send_login_code` and `auth_challenge` call Twilio with a Restricted API key that can only use Twilio Verify, read from the `mathpracs-web-app-twilio-credentials` secret (see the MathPracsWebAppCDK README for setup).

`send_login_code` reads the Cloudflare Turnstile secret key from the `mathpracs-web-app-turnstile-credentials` secret (see the MathPracsWebAppCDK README for setup).

`verify_login_code`, `refresh_login` and `logout` read the Cognito App Client secret from AWS Secrets Manager and reuse it for up to 1 hour.
7. `alarm_notifier` - Posts AWS CloudWatch alarm notifications (from AWS SNS) to the `#web-app` Discord channel.

To run the frontend locally (layout only: login works on the deployed stages, since the API only accepts requests from the CloudFront address and `config.json` only exists there):
```bash
cd frontend
npm install
npm run dev
```

### What Are The Components

React, Mantine, Vite, AWS S3, AWS CloudFront, AWS API Gateway, AWS Lambda, AWS Cognito, AWS DynamoDB, AWS SecretsManager, AWS CloudWatch, AWS SNS, Twilio Verify API, Discord API.
