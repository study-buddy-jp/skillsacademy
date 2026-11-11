# Remote jobs automation

This change adds public RSS/API discovery and link rechecks while preserving the existing jobs table contract.

- Sources: We Work Remotely, Remote.co, Upwork RSS, Freelancer RSS, Remotive API, RemoteOK API and Arbeitnow API.
- Discovery filters for explicit remote indicators and rejects obvious on-site indicators.
- Canonical URLs prevent duplicate imports.
- Existing rows are never deleted. HTTP 404/410 only adds a review label; it does not remove the listing. 403, 429 and network failures are inconclusive.
- Pay is blank unless the source supplies it. Reachable links are not represented as guaranteed-open vacancies.
- Existing account age confirmation remains unchanged; no platform age rules are bypassed.

## Render Cron Job setup

Create a Render Cron Job from this repository:
- Build: `pip install -r requirements.txt`
- Schedule (UTC): `0 */6 * * *`
- Start command: `python jobs_cron.py`
- Environment: `JOBS_FETCH_URL=https://YOUR-FLASK-SERVICE.onrender.com/jobs/fetch` and `CRON_KEY` (same strong random value as the Flask service).

Each six-hour run discovers new opportunities and rechecks up to 500 existing listings. Run tests with `python -m unittest discover -s tests -v`.

The cron service is separate from Streamlit and the Flask web process. Creating this code does not create the Render Cron Job; that service must be configured in Render.
