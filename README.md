### What Is This

This is the implementation of the MathPracs web app, whose infrastructure is defined in the https://github.com/ahsanjkhan/MathPracsWebAppCDK repository.

The purpose of this web app is to let parents and students enrolled in tutoring with MathPracs log in and see upcoming sessions, session history, and balances.

You can learn more about MathPracs at https://mathpracs.com

### How Does It Work

The `frontend/` folder is a React app built with Vite and Mantine, themed to match https://mathpracs.com. It has the login page (phone number, then the texted code) and, once logged in, a page showing the logged-in phone number with a Log out button.

The CodePipeline defined in MathPracsWebAppCDK builds the frontend and deploys it to an AWS S3 Bucket served by AWS CloudFront, along with a `config.json` containing that stage's API URL.

The `backend/` folder contains the AWS Lambda Functions:

1. `verify_service_setup` - CDK custom resource handler that creates, updates and deletes the Twilio Verify Service during deployment, including its per-phone-number daily rate limit.
2. `define_auth_challenge` - AWS Cognito trigger that decides the next login step: ask for the code, issue tokens, or fail after 5 wrong codes.
3. `create_auth_challenge` - AWS Cognito trigger that prepares the code challenge (Twilio Verify has already texted the code).
4. `verify_auth_challenge` - AWS Cognito trigger that checks the entered code with Twilio Verify.
5. `send_login_code` - `POST /login/code`. Checks the phone number against the StudentsMetadataV2 DynamoDB table and, if registered and not locked, asks Twilio Verify to text a login code.
6. `verify_login_code` - `POST /login/verify`. Counts the attempt in the login attempts DynamoDB table first (a phone number locks after 5 incorrect codes in a row; a successful login resets the count), creates the Cognito user on first login, then runs the Cognito custom login with the entered code and returns the login tokens.
7. `refresh_login` - `POST /login/refresh`. Exchanges the 14-day refresh token for new 1-hour tokens.
8. `logout` - `POST /logout`. Revokes the refresh token.

`verify_service_setup`, `send_login_code` and `verify_auth_challenge` call Twilio with a Restricted API key that can only use Twilio Verify, read from the `mathpracs-web-app-twilio-credentials` secret (see the MathPracsWebAppCDK README for setup).

`verify_login_code`, `refresh_login` and `logout` read the Cognito App Client secret from AWS Secrets Manager and reuse it for up to 1 hour.
9. `alarm_notifier` - Posts AWS CloudWatch alarm notifications (from AWS SNS) to the `#web-app-alarms` Discord channel.

To run the frontend locally (layout only: login works on the deployed stages, since the API only accepts requests from the CloudFront address and `config.json` only exists there):
```bash
cd frontend
npm install
npm run dev
```

### What Are The Components

React, Mantine, Vite, AWS S3, AWS CloudFront, AWS API Gateway, AWS Lambda, AWS Cognito, AWS DynamoDB, AWS SecretsManager, AWS CloudWatch, AWS SNS, Twilio Verify API, Discord API.
