"""Render Cron Job entry point."""
import os
import requests

def main():
    url=os.environ.get("JOBS_FETCH_URL","").strip()
    key=os.environ.get("CRON_KEY","").strip()
    if not url or not key:
        raise SystemExit("Configure JOBS_FETCH_URL and CRON_KEY.")
    response=requests.post(url,json={"key":key},timeout=180)
    response.raise_for_status()
    result=response.json()
    if not result.get("ok"):raise SystemExit("Jobs fetch did not complete successfully.")
    print(result)

if __name__=="__main__":main()
