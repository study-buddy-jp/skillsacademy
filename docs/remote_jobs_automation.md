# Remote jobs automation

## Render Cron Job

Create a separate Render **Cron Job** using the same private repository and the deployment branch after this PR is merged.

- Build command: `pip install -r requirements.txt`
- Schedule: `0 */6 * * *` (every six hours, UTC)
- Start command: `python jobs_cron.py`
- Environment variables:
  - `JOBS_FETCH_URL=https://YOUR-FLASK-SERVICE.onrender.com/jobs/fetch`
  - `CRON_KEY=<a long random secret>`

Set the same `CRON_KEY` on the Flask web service and Cron Job. Keep `APP_TOKEN`, Daraja, Paystack, Supabase and Brevo secrets in Render environment settings only.

## Behaviour and safeguards

- Discovers remote listings from public RSS feeds and public job-board APIs.
- Normalizes URLs while preserving query parameters that may identify a particular vacancy.
- Adds unseen listings and leaves existing records in place; it never deletes a job row.
- The owner dashboard archives/restores listings by status label rather than physically deleting them. Archived records remain available to the owner and are hidden from the member board.
- Checks up to 20 existing links per run, rotating through the retained history. A reachable link does **not** prove applications are still open; 404/410 links are marked for review, not automatically declared closed.
- New listings are marked `Status: Source listed`. Members should check the employer's official listing for current availability, country eligibility, age requirements, deadlines and application terms.
- Pay is stored only when the source supplies it. The importer does not infer salary or eligibility.
- Existing signup's 18+ confirmation remains unchanged. No age or platform eligibility checks are bypassed.
- Email alerts use the existing opt-in setting; admin registration notices contain only the member name and email.
- No database migration is required. Existing accounts, courses, certificates, M-Pesa and Paystack flows are not intentionally changed.

## Verification

The GitHub Actions workflow runs the unit tests and Python compilation checks on pull requests. The Cron Job must be created in Render after the code is approved and merged. Do not redeploy the live app until the review and checks are green.
