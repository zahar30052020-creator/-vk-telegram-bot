# Работа рядом — recruiting platform

The original VK community finder remains in this repository. Recruiting
features are added incrementally in a dedicated branch.

## Implemented foundation

- Separate SQLite store for platform data; it does not overwrite the VK finder DB.
- Telegram-based candidate profile creation: /candidate
- Employer registration: /employer
- Vacancy submission: /newvacancy
- Vacancy search: /jobs [city]
- Candidate application: /apply VACANCY_ID [message]
- Employer inbox: /applications
- Candidate application tracking: /myapplications
- Employer status updates and candidate notifications: /status APPLICATION_ID viewed|interview|rejected|hired
- Admin moderation queue: /moderation
- Employer verification: /verify EMPLOYER_ID
- Vacancy approval/rejection: /approve VACANCY_ID and /reject VACANCY_ID
- Public responsive website with city search and live vacancy cards.
- Read-only HTTP endpoints: GET /platform/health and GET /platform/vacancies
- Candidate data deletion: /deletecandidate CONFIRM
- Telegram ID lookup for initial admin setup: /myid
- Automated unit tests and GitHub Actions workflow.

## Telegram command examples

Candidate:
\`/candidate Иван | Саранск | 60000 | водитель, логистика | 2 года\`

Employer:
\`/employer ООО Ромашка | Анна\`

Vacancy:
\`/newvacancy Водитель | Саранск | 60000 | 90000 | Доставка по городу, график 5/2\`

Apply:
\`/apply 12 Готов выйти на работу на следующей неделе\`

Vacancies are always created with status pending. A vacancy can become public
only after an administrator verifies the employer and approves the vacancy.

## Required hosting configuration

Configure these environment variables in the hosting service:

- BOT_TOKEN — existing Telegram bot token (keep it secret).
- APP_SECRET — long random secret; do not rely on the generated fallback when
  running multiple workers or using VK OAuth.
- ADMIN_TELEGRAM_IDS — comma-separated Telegram numeric user IDs authorized
  to moderate and verify employers. Obtain your ID with /myid.
- TELEGRAM_WEBHOOK_SECRET — random 1–256 character secret using only letters,
  digits, underscores or hyphens. Admin commands are disabled without a valid
  Telegram webhook secret header.
- WEBHOOK_PUBLIC_URL — public base URL of the deployed service, e.g.
  https://vk-telegram-bot-r7cg.onrender.com. When both webhook variables and
  BOT_TOKEN are present, the app registers the Telegram webhook on startup.
- PLATFORM_DB_PATH — path on a persistent disk, e.g. /var/data/platform.db.
- DB_PATH — existing persistent path for the legacy VK finder database.

Do not paste tokens or secrets into source code or chat. Do not deploy the
recruiting platform to production until a persistent disk is mounted and the
environment variables are configured.

## Data and privacy

Candidate profiles are private by default. This initial version does not expose
candidate profiles or contact details in public HTTP endpoints. Employer
verification is manual. Only active vacancies are public. Add explicit,
auditable consent and account deletion/export workflows before enabling resume
search or marketing notifications.

## Current limitations

This is an MVP backend and Telegram command interface, not the finished
website/mobile product. Employer/candidate web dashboards, Telegram Mini App,
VK and MAX channel adapters, richer application status notifications, account
recovery, data export/deletion, rate limits, and production deployment checks
remain future milestones.
