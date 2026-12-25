# Работа рядом — recruiting platform

The original VK community finder bot remains in this repository. The recruiting
platform is being added incrementally in a dedicated branch so the existing
bot remains intact while each milestone is tested.

## Current milestone: platform foundation

- Separate recruiting data store, independent from the legacy VK finder DB.
- Initial entities: platform users, candidate profiles, employer profiles,
  vacancies, applications, and moderation events.
- Public read-only API for active vacancies.
- Health endpoint for deployment checks.
- No public candidate contact details and no automatic unsolicited messaging.

## Local run

The existing application entry point remains main.py. Install the existing
requirements, then run the Flask application as before. The platform module is
registered by the application and initializes its schema automatically.

Set PLATFORM_DB_PATH to a persistent disk path in production. Without a
persistent disk, SQLite data on many hosting services can be lost on redeploy.

## API

- GET /platform/health
- GET /platform/vacancies?city=Саранск&limit=10

Only vacancies with status active are returned. Employer and candidate
write flows, authentication, moderation UI, and channel adapters are later
milestones and must be implemented before public launch.

## Product principles

- One central recruiting database; Telegram, VK, MAX and web are channel
  adapters, not separate data silos.
- Separate candidate and employer experiences.
- Employer verification and vacancy moderation before publication.
- Explicit consent for resume visibility and notifications.
- No scraping competitor databases or unsolicited bulk messages.
