# Velora (first slice)
Needs Python 3.10+.

    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py seed_demo        # optional sample data
    python manage.py runserver       # http://127.0.0.1:8000
    python manage.py test

Works: accounts, business setup, services, search, booking with overlap and opening-hours checks,
cancellation, owner-only workspace, /admin (run `python manage.py createsuperuser`).

Team members each have their own calendar. Uses Django templates and SQLite for now.

Not built yet: payments, subscriptions, individual staff shifts and leave, notifications, reviews, REST API,
Next.js frontend, PostgreSQL, Redis/Celery, AI, healthcare. Do not deploy for real customers yet.

## Accounts and approval
Locally the activation link prints in the terminal. New businesses stay hidden until an admin ticks
"approved" at /admin.

## Read-only API
`/api/businesses/`, `/api/businesses/<id>/`, `/api/services/<id>/slots/?date=YYYY-MM-DD` (approved businesses only).

## Reminders
Run `python manage.py send_reminders` every hour (cron or a Render cron job) to email customers 24 hours before.

## Deploy on Render
1. Push this folder to a GitHub repository.
2. In Render choose New > Blueprint and select the repository.
3. Enter the admin values and your Brevo API key when asked. Free Render services block SMTP, so email goes through Brevo's HTTPS API.
Check the free plan's limits first (database expiry, blocked email ports); real clients need a paid plan.
