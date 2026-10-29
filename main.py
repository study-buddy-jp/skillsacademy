"""M-Pesa payment service (Buy Goods STK push) for the Skills Academy app.

Runs on Render. Every secret comes from Render's Environment settings,
never from this file.
"""
import base64
import hmac
import os
import re
import time
from datetime import datetime, timedelta, timezone

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)


def env(name, default=""):
    return os.environ.get(name, default).strip()


CONSUMER_KEY = env("DARAJA_CONSUMER_KEY")
CONSUMER_SECRET = env("DARAJA_CONSUMER_SECRET")
STORE_NUMBER = env("DARAJA_STORE_NUMBER")   # head office number (BusinessShortCode)
TILL_NUMBER = env("DARAJA_TILL_NUMBER")     # your Buy Goods till (PartyB)
PASSKEY = env("DARAJA_PASSKEY")
CALLBACK_TOKEN = env("CALLBACK_TOKEN")      # long random text, part of the callback address
APP_TOKEN = env("APP_TOKEN")                # shared secret between this service and the app
PUBLIC_URL = env("PUBLIC_URL").rstrip("/")  # e.g. https://skills-pay.onrender.com
SUPABASE_URL = env("SUPABASE_URL").rstrip("/")
SUPABASE_KEY = env("SUPABASE_KEY")
DARAJA = env("DARAJA_BASE", "https://api.safaricom.co.ke")
TEST_AMOUNT = env("TEST_AMOUNT")            # set to 1 ONLY while testing; remove afterwards

# These lists and prices must match app.py. The service decides every price.
MONEY = ["Forex trading", "Affiliate marketing", "Freelancing", "Digital marketing", "Data entry"]
WRITING = ["Writing for freelancing", "Transcribing", "Copywriting"]
CREATIVE = ["Video editing", "Graphic design", "Social media management", "Advertising and ads"]
TECH = ["Training AI", "Python", "HTML", "JavaScript", "CSS", "Web development",
        "App development", "Coding basics", "Cyber security", "Ethical hacking"]
QUICK = ["Content creation tips"]

PRICES_KES = {}
for _s in MONEY:
    PRICES_KES[_s] = 650
for _s in WRITING + CREATIVE + TECH:
    PRICES_KES[_s] = 500
for _s in QUICK:
    PRICES_KES[_s] = 300


# ---------------- Database (Supabase REST) ----------------
def db_headers():
    h = {"apikey": SUPABASE_KEY, "Content-Type": "application/json"}
    if SUPABASE_KEY.startswith("eyJ"):  # older service_role keys are JWTs
        h["Authorization"] = f"Bearer {SUPABASE_KEY}"
    return h


def db_insert(row):
    r = requests.post(f"{SUPABASE_URL}/rest/v1/payments", headers=db_headers(), json=row, timeout=15)
    r.raise_for_status()


def db_select(params):
    r = requests.get(f"{SUPABASE_URL}/rest/v1/payments", headers=db_headers(), params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def db_update(checkout_id, fields, only_status=None):
    params = {"checkout_id": f"eq.{checkout_id}"}
    if only_status:
        params["status"] = f"eq.{only_status}"
    r = requests.patch(f"{SUPABASE_URL}/rest/v1/payments", headers=db_headers(), params=params, json=fields, timeout=15)
    r.raise_for_status()


# ---------------- Helpers ----------------
def authorized():
    sent = request.headers.get("X-App-Token", "")
    return bool(APP_TOKEN) and hmac.compare_digest(sent, APP_TOKEN)


def normalize_phone(raw):
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 10 and digits.startswith("0"):
        digits = "254" + digits[1:]
    elif len(digits) == 9 and digits[0] in "17":
        digits = "254" + digits
    if re.fullmatch(r"254[17]\d{8}", digits):
        return digits
    return None


_token = {"value": None, "exp": 0.0}


def get_token():
    if _token["value"] and time.time() < _token["exp"] - 60:
        return _token["value"]
    r = requests.get(
        f"{DARAJA}/oauth/v1/generate",
        params={"grant_type": "client_credentials"},
        auth=(CONSUMER_KEY, CONSUMER_SECRET),
        timeout=20,
    )
    r.raise_for_status()
    data = r.json()
    _token["value"] = data["access_token"]
    _token["exp"] = time.time() + int(data.get("expires_in", 3599))
    return _token["value"]


def stamp_and_password():
    ts = datetime.now(timezone(timedelta(hours=3))).strftime("%Y%m%d%H%M%S")
    pw = base64.b64encode(f"{STORE_NUMBER}{PASSKEY}{ts}".encode()).decode()
    return ts, pw


def query_stk(checkout_id):
    ts, pw = stamp_and_password()
    r = requests.post(
        f"{DARAJA}/mpesa/stkpushquery/v1/query",
        json={
            "BusinessShortCode": STORE_NUMBER,
            "Password": pw,
            "Timestamp": ts,
            "CheckoutRequestID": checkout_id,
        },
        headers={"Authorization": f"Bearer {get_token()}"},
        timeout=20,
    )
    return r.json()


def record_result(checkout_id, code, desc, metadata):
    rows = db_select({"checkout_id": f"eq.{checkout_id}", "select": "*"})
    if not rows:
        return
    row = rows[0]
    if str(code) != "0":
        if row["status"] == "pending":
            db_update(checkout_id, {"status": "failed", "result_desc": desc or "Payment failed"})
        return
    items = {i.get("Name"): i.get("Value") for i in (metadata or {}).get("Item", [])}
    try:
        paid = float(items.get("Amount") or 0)
    except (TypeError, ValueError):
        paid = 0.0
    if paid + 0.001 < row["amount"]:
        db_update(checkout_id, {"status": "failed", "result_desc": "Amount paid was too low"})
        return
    fields = {"status": "paid", "result_desc": desc or "Paid"}
    if items.get("MpesaReceiptNumber"):
        fields["receipt"] = str(items["MpesaReceiptNumber"]).upper()
    db_update(checkout_id, fields)


# ---------------- Routes ----------------
@app.get("/health")
def health():
    needed = {
        "DARAJA_CONSUMER_KEY": CONSUMER_KEY, "DARAJA_CONSUMER_SECRET": CONSUMER_SECRET,
        "DARAJA_STORE_NUMBER": STORE_NUMBER, "DARAJA_TILL_NUMBER": TILL_NUMBER,
        "DARAJA_PASSKEY": PASSKEY, "CALLBACK_TOKEN": CALLBACK_TOKEN, "APP_TOKEN": APP_TOKEN,
        "PUBLIC_URL": PUBLIC_URL, "SUPABASE_URL": SUPABASE_URL, "SUPABASE_KEY": SUPABASE_KEY,
    }
    missing = [name for name, value in needed.items() if not value]
    return jsonify(ok=not missing, missing=missing, test_mode=bool(TEST_AMOUNT))


@app.post("/pay")
def pay():
    if not authorized():
        return jsonify(error="unauthorized"), 401
    body = request.get_json(silent=True) or {}
    skill = body.get("skill")
    phone = normalize_phone(body.get("phone"))
    if skill not in PRICES_KES:
        return jsonify(error="Unknown skill."), 400
    if not phone:
        return jsonify(error="Enter a valid Safaricom number, like 0712345678."), 400

    # The price is always decided here, never by the app or the browser.
    amount = int(TEST_AMOUNT) if TEST_AMOUNT.isdigit() else PRICES_KES[skill]

    try:
        already = db_select({"phone": f"eq.{phone}", "skill": f"eq.{skill}", "status": "eq.paid", "select": "checkout_id"})
        if already:
            return jsonify(already_paid=True)
        since = int(time.time()) - 600
        recent = db_select({"phone": f"eq.{phone}", "created_ts": f"gte.{since}", "select": "checkout_id"})
        if len(recent) >= 3:
            return jsonify(error="Too many attempts. Please wait a few minutes and try again."), 429

        ts, pw = stamp_and_password()
        payload = {
            "BusinessShortCode": STORE_NUMBER,
            "Password": pw,
            "Timestamp": ts,
            "TransactionType": "CustomerBuyGoodsOnline",
            "Amount": amount,
            "PartyA": phone,
            "PartyB": TILL_NUMBER,
            "PhoneNumber": phone,
            "CallBackURL": f"{PUBLIC_URL}/cb/{CALLBACK_TOKEN}",
            "AccountReference": "Academy",
            "TransactionDesc": "Course",
        }
        r = requests.post(
            f"{DARAJA}/mpesa/stkpush/v1/processrequest",
            json=payload,
            headers={"Authorization": f"Bearer {get_token()}"},
            timeout=30,
        )
        data = r.json()
    except Exception:
        app.logger.exception("Could not start STK push")
        return jsonify(error="Could not reach M-Pesa. Please try again."), 502

    if str(data.get("ResponseCode")) != "0":
        app.logger.error("STK push rejected: %s", data)
        return jsonify(error="M-Pesa could not start the payment. Please try again."), 502

    checkout_id = data["CheckoutRequestID"]
    db_insert({
        "checkout_id": checkout_id, "phone": phone, "skill": skill, "amount": amount,
        "status": "pending", "created_ts": int(time.time()),
    })
    return jsonify(checkout_id=checkout_id)


@app.post("/cb/<token>")
def callback(token):
    if not CALLBACK_TOKEN or not hmac.compare_digest(token, CALLBACK_TOKEN):
        return "", 404
    data = request.get_json(silent=True) or {}
    cb = (data.get("Body") or {}).get("stkCallback") or {}
    checkout_id = cb.get("CheckoutRequestID")
    if checkout_id:
        try:
            record_result(checkout_id, cb.get("ResultCode"), cb.get("ResultDesc"), cb.get("CallbackMetadata"))
        except Exception:
            app.logger.exception("Could not record callback")
    return jsonify(ResultCode=0, ResultDesc="Accepted")


@app.get("/status/<checkout_id>")
def status(checkout_id):
    if not authorized():
        return jsonify(error="unauthorized"), 401
    rows = db_select({"checkout_id": f"eq.{checkout_id}", "select": "*"})
    if not rows:
        return jsonify(error="Not found"), 404
    row = rows[0]

    # If the confirmation has not arrived yet (for example the service was asleep),
    # ask M-Pesa directly.
    if row["status"] == "pending" and time.time() - row["created_ts"] > 10:
        try:
            q = query_stk(checkout_id)
            code = q.get("ResultCode")
            if code is not None and "errorCode" not in q:
                if str(code) == "0":
                    db_update(checkout_id, {"status": "paid", "result_desc": "Paid"}, only_status="pending")
                else:
                    db_update(checkout_id, {"status": "failed", "result_desc": q.get("ResultDesc") or "Payment failed"}, only_status="pending")
                row = db_select({"checkout_id": f"eq.{checkout_id}", "select": "*"})[0]
        except Exception:
            app.logger.exception("STK query failed")

    return jsonify(status=row["status"], skill=row["skill"], message=row.get("result_desc") or "")


@app.post("/restore")
def restore():
    if not authorized():
        return jsonify(error="unauthorized"), 401
    body = request.get_json(silent=True) or {}
    phone = normalize_phone(body.get("phone"))
    receipt = (body.get("receipt") or "").strip().upper()
    if not phone or len(receipt) < 8:
        return jsonify(error="Enter the phone number and the M-Pesa confirmation code."), 400
    rows = db_select({"phone": f"eq.{phone}", "status": "eq.paid", "select": "skill,receipt"})
    if not any(r.get("receipt") == receipt for r in rows):
        return jsonify(error="No payment found for that phone number and code."), 404
    return jsonify(skills=sorted({r["skill"] for r in rows}))
