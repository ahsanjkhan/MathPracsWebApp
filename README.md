### What Is This

This is the implementation of the MathPracs web app, whose infrastructure is defined in the https://github.com/ahsanjkhan/MathPracsWebAppCDK repository.

The purpose of this web app is to let parents and students enrolled in tutoring with MathPracs log in and see upcoming sessions, session history, and balances.

You can learn more about MathPracs at https://mathpracs.com

### How Does It Work

The `frontend/` folder is a React app built with Vite and Mantine, themed to match https://mathpracs.com. Every page has a top bar (Mantine `AppShell`) with the simple MathPracs logo; once logged in, its ☰ menu shows "Logged in as …" and Log out (kept behind the menu on purpose, since logging back in costs a texted code and each number gets 10 a day). The logos are in `frontend/public/` (`logo-simple.png` for the bar, `logo-detailed.jpg` on the login page). It has the login page (the detailed logo, the phone number and a Cloudflare Turnstile bot check, then the texted code) and, once logged in, a home page with one section per student linked to the phone number: the student's next 3 sessions (in the student's timezone; each session shows the date in bold, the time on its own line, then small badges: "With <tutor>" and Demo for demo sessions), ordered by nearest next session and a small balance line with a grey (i) icon that, when tapped, opens a small popover saying charges are added every Sunday for the previous week and payments appear once received. Each card has a View details button, a Make payment button (opening, in a new tab, the Google Doc with the payment details of whoever collects that student's payments, shown when there is one) and a Meeting Info & Homework Uploads button (opening the student's Google Doc in a new tab, shown when the student has one). View details opens that student's page with three tabs, each with its own URL (`/students/<name>/upcoming`, `/history`, `/payments`): all upcoming sessions; completed sessions by month (green Completed, red No-show and Demo badges); and the balance (with the same Make payment button and a small note that charges are added every Sunday for the previous week and payments appear once received) with weekly charges (shown by the Sunday–Saturday week they cover, under the month the week ends) and payments by month. History and payments switch months with arrows and a month dropdown, starting at the current month and going back to January 2026. Icons come from Tabler Icons. It uses React Router (`/` for the home page, `/login` for the login page) and calls the API on the same site under `/api/` (for example `GET /api/students`), which CloudFront forwards to API Gateway. The login tokens live only in `HttpOnly` cookies (`__Host-id_token` and `__Host-refresh_token`, both `Secure; SameSite=Strict; Path=/`) that page scripts can't read; CloudFront copies the ID token cookie into the `Authorization` header for API Gateway's Cognito authorizer. The page only keeps a "logged in" flag in local storage (and replaces tokens or phone numbers stored there by older versions); the phone number shown in the menu stays in memory, taken from the API (`GET /students` and the upcoming sessions route both return it). When the API answers 401 because the 5-minute ID token expired, the page calls `POST /api/login/refresh` once and retries; if that also fails, it shows the login page.

The CodePipeline defined in MathPracsWebAppCDK builds the frontend and deploys it to an AWS S3 Bucket served by AWS CloudFront, along with a `config.json` containing that stage's Cloudflare Turnstile site key (and the API URL, which the page no longer uses).

The `backend/` folder contains the AWS Lambda Functions:

1. `verify_service_setup` - CDK custom resource handler that creates, updates and deletes the Twilio Verify Service during deployment, including its per-phone-number daily rate limit.
2. `auth_challenge` - AWS Cognito trigger for all three custom login steps, chosen by the event's `triggerSource`: decide the next step (ask for the code, issue tokens, or fail after 5 wrong codes), prepare the code challenge (Twilio Verify has already texted the code), and check the entered code with Twilio Verify.
3. `send_login_code` - `POST /login/code`. Checks the Cloudflare Turnstile token with Cloudflare first (no code is sent if the check fails or Cloudflare can't be reached), then checks the phone number against the StudentsMetadataV2 DynamoDB table and, if registered and not locked, asks Twilio Verify to text a login code and records when it was sent in the login attempts DynamoDB table. A lock lasts 1 hour; an expired lock is cleared here before sending.
4. `verify_login_code` - `POST /login/verify`. Answers "That code didn't work" for unregistered numbers too (only the Turnstile-protected send step says a number isn't registered), and only counts an attempt if a code was sent to that number in the last 10 minutes, so nobody can lock a number without passing Turnstile and triggering a real text. It counts the attempt in the login attempts DynamoDB table first (a phone number locks for 1 hour after 5 incorrect codes in a row; a successful login resets the count), creates the Cognito user on first login, then runs the Cognito custom login with the entered code and sets the ID token and refresh token cookies (both kept for 14 days; the ID token inside is only valid for 5 minutes).
5. `refresh_login` - `POST /login/refresh`. Reads the refresh token cookie (and the phone number from the expired ID token cookie, which Cognito needs for the request) and sets a new ID token cookie, valid for 5 minutes. If the refresh token is missing or rejected, it clears both cookies and returns 401.
6. `logout` - `POST /logout`. Revokes the refresh token from its cookie and clears both cookies.
7. `students_api` - The parent/student portal's read-only data API, one Lambda that routes with AWS Lambda Powertools. API Gateway's Cognito authorizer checks the ID token first, and every request then looks up the students linked to the logged-in phone number (the Cognito username) in StudentsMetadataV2, so a removed number loses access immediately:
   - `GET /students` - the logged-in phone number (`phoneNumber`, shown as "Logged in as …") and the linked students, each with their StudentsV2 balance, Google Doc link (`docUrl`, only if it is a `https://docs.google.com/` address) and payment doc link (`paymentDocUrl`, read from the SSM parameter `/mathpracs/payment-doc-url/<paymentCollectedBy>`, only if it is a `https://docs.google.com/` address; each collector's parameter is read once per request, and a failed read hides the link and emits a metric instead of failing the request), `studentTimezone` and next 3 upcoming sessions (each with its tutor's first name from TutorsV2, of which the Lambda may only read `tutorId` and `tutorName`), sorted by nearest next session (students with none come last, alphabetically), so the home page needs one call however many students a phone has. Students are read 10 at a time in parallel.
   - `GET /students/{studentName}/sessions/upcoming?limit=N` - the student's upcoming sessions, found by querying the Sessions table's `summary-utcStart-index` for the exact titles `<Student> Tutoring` and `<Student> Tutoring Demo`. Which sessions show matches the session reminders: none if the student has no `studentTimezone` or isn't in StudentsV2, and only sessions with both UTC times.
   - `GET /students/{studentName}/sessions/history` - all of the student's completed sessions, newest first, each with its kind (`regular`, `demo` or `noShow`, from the exact titles `<Student> Tutoring`, `<Student> Tutoring Demo` and `<Student> Tutoring (no-show)`) and tutor name. Empty if the student has no `studentTimezone` or isn't in StudentsV2.
   - `GET /students/{studentName}/payments` - the student's balance, payment doc link (`paymentDocUrl`, as in `GET /students`) and every Transactions entry: weekly charges with the Sunday–Saturday week they billed (worked out from the charge's timestamp with Payment Reminders' own formula) and payments with their timestamp. Who collected a payment is never returned.

`auth_challenge`, `send_login_code`, `verify_login_code` and `students_api` are invoked every minute with a `{"warmup": true}` event. On that event they only run their setup (read secrets, including the Turnstile secret for `send_login_code`, prepare the Twilio client, a 1-item DynamoDB read, for `verify_login_code` a Cognito lookup of a non-existent `warmup` user, and for `students_api` a lookup of a non-existent `warmup` student and session) so real logins find them warm; they never send or check codes or write to any table.

`verify_service_setup`, `send_login_code` and `auth_challenge` call Twilio with a Restricted API key that can only use Twilio Verify, read from the `mathpracs-web-app-twilio-credentials` secret (see the MathPracsWebAppCDK README for setup).

`send_login_code` reads the Cloudflare Turnstile secret key from the `mathpracs-web-app-turnstile-credentials` secret (see the MathPracsWebAppCDK README for setup).

`verify_login_code`, `refresh_login` and `logout` read the Cognito App Client secret from AWS Secrets Manager and reuse it for up to 1 hour.
8. `alarm_notifier` - Posts AWS CloudWatch alarm notifications (from AWS SNS) to the `#web-app` Discord channel, each with a link to the alarm and a logs link (2 minutes either side of the alarm) for every Lambda that emits metrics, since several of them emit the same metrics.

The `scripts/` folder has `get_google_refresh_token.py`, which gets the Google refresh token (Google Calendar events access only) stored in the `mathpracs-web-app-google-credentials` secret. It has its own pinned dependencies in `scripts/requirements.in` and `scripts/requirements.txt`. See the MathPracsWebAppCDK README for when and how to run it.

To run the frontend locally (layout only: login works on the deployed stages, since the API is only reachable on the stage's own domain under `/api/` and `config.json` only exists there):
```bash
cd frontend
npm install
npm run dev
```

### Running The Unit Tests (Required Before Every Pull Request)

Run the unit tests locally and make sure they pass before raising a Pull Request. The CodePipeline in MathPracsWebAppCDK also runs them before deploying, and stops without deploying to Beta or Prod if any fail. The backend tests use pytest, with moto standing in for DynamoDB and CloudWatch and the Twilio, Cloudflare and Cognito calls replaced by test doubles, so they never touch AWS or send a text. Every Lambda has a `tests/` folder and runs on its own (`students_api`, `send_login_code`, `verify_login_code`, `refresh_login`, `logout`, `auth_challenge`, `verify_service_setup` and `alarm_notifier`):
```bash
cd backend/students_api
python3 -m venv .venv && source .venv/bin/activate
pip install --require-hashes -r requirements-dev.txt
python -m pytest
```

Python dependencies are pinned to exact versions with hashes, so the pipeline installs exactly what was tested. Each Lambda lists the packages it uses directly in `requirements.in` (test tools are added in `requirements-dev.in`); never edit the `.txt` files by hand. To add or upgrade a package, edit the `.in` file, then regenerate both `.txt` files under Python 3.10 (the Lambda runtime) with pip-tools, from the Lambda's folder:
```bash
finch run --rm -v "$PWD":/w -w /w public.ecr.aws/docker/library/python:3.10 sh -c "pip install -q pip-tools && pip-compile -q --generate-hashes --allow-unsafe --strip-extras -o requirements.txt requirements.in && pip-compile -q --generate-hashes --allow-unsafe --strip-extras -o requirements-dev.txt requirements-dev.in"
```

The frontend has its own unit tests, using Vitest and React Testing Library (in `frontend/src/*.test.tsx`):
```bash
cd frontend
npm install
npm test
```

### What Are The Components

React, Mantine, Vite, AWS S3, AWS CloudFront, AWS API Gateway, AWS Lambda, AWS Cognito, AWS DynamoDB, AWS SecretsManager, AWS CloudWatch, AWS SNS, Twilio Verify API, Discord API.
