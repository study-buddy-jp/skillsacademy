"""Skills Academy service: M-Pesa payments, student accounts, progress, quizzes,
certificates, job alerts and the owner dashboard.

Runs on Render. Every secret comes from Render's Environment settings, never from this file.
"""
import base64
import hmac
import json
import os
import re
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps

import requests
from flask import Flask, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)


def env(name, default=""):
    return os.environ.get(name, default).strip()


# ---- M-Pesa (Daraja) ----
CONSUMER_KEY = env("DARAJA_CONSUMER_KEY")
CONSUMER_SECRET = env("DARAJA_CONSUMER_SECRET")
STORE_NUMBER = env("DARAJA_STORE_NUMBER")   # head office number (BusinessShortCode)
TILL_NUMBER = env("DARAJA_TILL_NUMBER")     # your Buy Goods till (PartyB)
PASSKEY = env("DARAJA_PASSKEY")
CALLBACK_TOKEN = env("CALLBACK_TOKEN")      # long random text, part of the callback address
APP_TOKEN = env("APP_TOKEN")                # shared secret between this service and the app
PUBLIC_URL = env("PUBLIC_URL").rstrip("/")  # e.g. https://skills-pay.onrender.com
DARAJA = env("DARAJA_BASE", "https://api.safaricom.co.ke")
TEST_AMOUNT = env("TEST_AMOUNT")            # set to 1 ONLY while testing; remove afterwards

# ---- Database ----
SUPABASE_URL = env("SUPABASE_URL").rstrip("/")
SUPABASE_KEY = env("SUPABASE_KEY")

# ---- Owner and codes ----
ADMIN_EMAIL = env("ADMIN_EMAIL").lower()    # the email you sign up with: unlocks the Admin dashboard
OWNER_CODE = env("OWNER_CODE")              # unlocks every skill for you
ACCESS_CODES = [c.strip() for c in env("ACCESS_CODES").split(",") if c.strip()]  # gift codes, one skill each

# ---- Email (Brevo HTTP API; Render's free plan blocks normal SMTP) ----
BREVO_API_KEY = env("BREVO_API_KEY")
MAIL_FROM = env("MAIL_FROM")                # a sender address you verified in Brevo
MAIL_FROM_NAME = env("MAIL_FROM_NAME", "Skills Academy")
APP_URL = env("APP_URL")                    # your Streamlit address, used in emails

# ---- Skills and prices (must match app.py; the server decides every price) ----
MONEY = ["Forex trading", "Affiliate marketing", "Digital marketing", "Data entry"]
WRITING = ["Writing for freelancing", "Transcribing", "Copywriting"]
CREATIVE = ["Video editing", "Graphic design", "Social media management", "Advertising and ads"]
TECH = ["Training AI", "Python", "HTML", "JavaScript", "CSS", "Web development",
        "App development", "Coding basics", "Cyber security", "Ethical hacking"]
QUICK = ["Content creation tips"]
ALL_SKILLS = MONEY + WRITING + CREATIVE + TECH + QUICK

GROUP_SKILLS = {"Money skills": MONEY, "Freelance writing": WRITING,
                "Creative skills": CREATIVE, "Tech skills": TECH, "All skills": ALL_SKILLS}
BUNDLE_KES = {"Money skills": 2100, "Freelance writing": 1200, "Creative skills": 1600,
              "Tech skills": 4000, "All skills": 7500}

PRICES_KES = {}
for _s in MONEY:
    PRICES_KES[_s] = 650
for _s in WRITING + CREATIVE + TECH:
    PRICES_KES[_s] = 500
for _s in QUICK:
    PRICES_KES[_s] = 300
for _k, _v in BUNDLE_KES.items():
    PRICES_KES["BUNDLE:" + _k] = _v


def expand(skill):
    """Skills a purchase row gives access to."""
    if skill == "*":
        return list(ALL_SKILLS)
    if skill.startswith("BUNDLE:"):
        return list(GROUP_SKILLS.get(skill[7:], []))
    return [skill]


# ---------------- Database (Supabase REST) ----------------
def db_headers():
    h = {"apikey": SUPABASE_KEY, "Content-Type": "application/json"}
    if SUPABASE_KEY.startswith("eyJ"):  # older service_role keys are JWTs
        h["Authorization"] = f"Bearer {SUPABASE_KEY}"
    return h


def _url(table):
    return f"{SUPABASE_URL}/rest/v1/{table}"


def db_select(table, params=None):
    r = requests.get(_url(table), headers=db_headers(), params=params or {}, timeout=15)
    r.raise_for_status()
    return r.json()


def db_all(table, params=None):
    """Read every row (Supabase returns at most 1000 per request)."""
    out, offset = [], 0
    while True:
        p = dict(params or {})
        p["limit"] = 1000
        p["offset"] = offset
        page = db_select(table, p)
        out.extend(page)
        if len(page) < 1000:
            return out
        offset += 1000


def db_insert(table, row):
    r = requests.post(_url(table), headers=db_headers(), json=row, timeout=15)
    r.raise_for_status()


def db_update(table, match, fields):
    params = {k: f"eq.{v}" for k, v in match.items()}
    r = requests.patch(_url(table), headers=db_headers(), params=params, json=fields, timeout=15)
    r.raise_for_status()


def db_delete(table, match):
    params = {k: f"eq.{v}" for k, v in match.items()}
    r = requests.delete(_url(table), headers=db_headers(), params=params, timeout=15)
    r.raise_for_status()


def now():
    return int(time.time())


def uid():
    return uuid.uuid4().hex


# ---------------- Helpers ----------------
def authorized():
    sent = request.headers.get("X-App-Token", "")
    return bool(APP_TOKEN) and hmac.compare_digest(sent, APP_TOKEN)


def need_app(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not authorized():
            return jsonify(error="unauthorized"), 401
        return fn(*a, **kw)
    return wrapper


def body():
    return request.get_json(silent=True) or {}


def normalize_phone(raw):
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 10 and digits.startswith("0"):
        digits = "254" + digits[1:]
    elif len(digits) == 9 and digits[0] in "17":
        digits = "254" + digits
    if re.fullmatch(r"254[17]\d{8}", digits):
        return digits
    return None


EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")


def clean_email(raw):
    e = (raw or "").strip().lower()
    return e if EMAIL_RE.match(e) and len(e) <= 254 else None


def is_admin(email):
    return bool(ADMIN_EMAIL) and email == ADMIN_EMAIL


def count_attempts(kind, key, window):
    rows = db_select("attempts", {"kind": f"eq.{kind}", "key": f"eq.{key}",
                                  "ts": f"gte.{now() - window}", "select": "id"})
    return len(rows)


def log_attempt(kind, key):
    db_insert("attempts", {"id": uid(), "kind": kind, "key": key, "ts": now()})


# ---------------- Sessions ----------------
SESSION_DAYS = 30


def make_session(email):
    token = secrets.token_urlsafe(32)
    db_insert("sessions", {"token": token, "email": email, "created_ts": now()})
    return token


def user_email(b):
    """Email for the session token in the request body, or None."""
    token = (b.get("token") or "")
    if not token or len(token) > 100:
        return None
    rows = db_select("sessions", {"token": f"eq.{token}", "select": "email,created_ts"})
    if not rows or now() - rows[0]["created_ts"] > SESSION_DAYS * 86400:
        return None
    return rows[0]["email"]


def need_user(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not authorized():
            return jsonify(error="unauthorized"), 401
        b = body()
        email = user_email(b)
        if not email:
            return jsonify(error="Please sign in again.", signed_out=True), 401
        return fn(email, b, *a, **kw)
    return wrapper


def need_admin(fn):
    @wraps(fn)
    @need_user
    def wrapper(email, b, *a, **kw):
        if not is_admin(email):
            return jsonify(error="Not allowed."), 403
        return fn(email, b, *a, **kw)
    return wrapper


def entitlements(email):
    owned = set()
    for r in db_select("payments", {"email": f"eq.{email}", "status": "eq.paid", "select": "skill"}):
        owned.update(expand(r["skill"]))
    return owned


def build_me(email):
    user = db_select("users", {"email": f"eq.{email}", "select": "email,name,alerts"})[0]
    pay_rows = db_select("payments", {"email": f"eq.{email}", "status": "eq.paid",
                                      "select": "skill,amount,receipt,created_ts,result_desc",
                                      "order": "created_ts.desc"})
    owned = set()
    for r in pay_rows:
        owned.update(expand(r["skill"]))
    progress = {}
    for r in db_select("progress", {"email": f"eq.{email}", "select": "skill,lesson"}):
        progress.setdefault(r["skill"], []).append(r["lesson"])
    quiz = {}
    for r in db_select("quiz_results", {"email": f"eq.{email}", "select": "skill,level,score,total,passed"}):
        cur = quiz.setdefault(r["skill"], {}).get(r["level"])
        ratio = r["score"] / r["total"] if r["total"] else 0
        if cur is None or ratio > cur["ratio"]:
            quiz[r["skill"]][r["level"]] = {"score": r["score"], "total": r["total"], "ratio": ratio,
                                            "passed": bool(r["passed"]) or bool(cur and cur["passed"])}
        elif r["passed"]:
            cur["passed"] = True
    certs = db_select("certificates", {"email": f"eq.{email}", "select": "id,skill,ts"})
    jobs_unlocked = is_admin(email) or bool(db_select("job_access", {"email": f"eq.{email}", "select": "email"}))
    receipts = [{"skill": r["skill"], "amount": r["amount"], "receipt": r.get("receipt") or "",
                 "ts": r["created_ts"], "note": r.get("result_desc") or ""}
                for r in pay_rows if r["amount"] and r["amount"] > 0][:20]
    return {
        "email": user["email"], "name": user["name"], "alerts": bool(user["alerts"]),
        "is_admin": is_admin(email), "skills": sorted(owned), "progress": progress,
        "quiz": quiz, "certs": certs, "receipts": receipts, "jobs_unlocked": jobs_unlocked,
    }


# ---------------- Email ----------------
def email_enabled():
    return bool(BREVO_API_KEY and MAIL_FROM)


def send_email(to, subject, html):
    if not email_enabled():
        return False
    try:
        r = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": BREVO_API_KEY, "Content-Type": "application/json"},
            json={"sender": {"name": MAIL_FROM_NAME, "email": MAIL_FROM},
                  "to": [{"email": to}], "subject": subject, "htmlContent": html},
            timeout=20,
        )
        return r.status_code < 300
    except Exception:
        app.logger.exception("Email failed")
        return False


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def job_email_html(job):
    """A teaser only. The link and details are inside the app, for students who unlocked the job board."""
    pay = f"<p><b>Pay:</b> {esc(job['pay'])}</p>" if job.get("pay") else ""
    app_line = f'<p><a href="{esc(APP_URL)}">Open {esc(MAIL_FROM_NAME)}</a></p>' if APP_URL else ""
    return (
        f"<h2>New opportunity: {esc(job['title'])}</h2>"
        f"<p><b>Platform:</b> {esc(job.get('platform') or '')}</p>{pay}"
        "<p><b>How to see the full details:</b> the job board is for students who have earned a certificate. "
        "Sign in, open the <b>Jobs</b> tab and enter your certificate number to unlock it. "
        "Each certificate number works for one account only.</p>"
        "<p>No certificate yet? Finish all the lessons and quizzes of any skill and you will earn one.</p>"
        f"{app_line}"
        "<p style='color:#666'>Always check a job is genuine and never pay anyone to get a job.</p>"
        "<p style='color:#888;font-size:12px'>You get this because job alerts are on for your account. "
        "To stop them, sign in, open Account and switch off job alerts.</p>"
    )


def send_job_emails(job, recipients):
    for to in recipients:
        send_email(to, f"New job: {job['title']}", job_email_html(job))
        time.sleep(0.2)


# ---------------- M-Pesa ----------------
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
        json={"BusinessShortCode": STORE_NUMBER, "Password": pw, "Timestamp": ts,
              "CheckoutRequestID": checkout_id},
        headers={"Authorization": f"Bearer {get_token()}"},
        timeout=20,
    )
    return r.json()


def record_result(checkout_id, code, desc, metadata):
    rows = db_select("payments", {"checkout_id": f"eq.{checkout_id}", "select": "*"})
    if not rows:
        return
    row = rows[0]
    if str(code) != "0":
        if row["status"] == "pending":
            db_update("payments", {"checkout_id": checkout_id}, {"status": "failed", "result_desc": desc or "Payment failed"})
        return
    items = {i.get("Name"): i.get("Value") for i in (metadata or {}).get("Item", [])}
    try:
        paid = float(items.get("Amount") or 0)
    except (TypeError, ValueError):
        paid = 0.0
    if paid + 0.001 < row["amount"]:
        db_update("payments", {"checkout_id": checkout_id}, {"status": "failed", "result_desc": "Amount paid was too low"})
        return
    fields = {"status": "paid", "result_desc": desc or "Paid"}
    if items.get("MpesaReceiptNumber"):
        fields["receipt"] = str(items["MpesaReceiptNumber"]).upper()
    db_update("payments", {"checkout_id": checkout_id}, fields)


# ---------------- Routes: health ----------------
@app.get("/health")
def health():
    needed = {
        "DARAJA_CONSUMER_KEY": CONSUMER_KEY, "DARAJA_CONSUMER_SECRET": CONSUMER_SECRET,
        "DARAJA_STORE_NUMBER": STORE_NUMBER, "DARAJA_TILL_NUMBER": TILL_NUMBER,
        "DARAJA_PASSKEY": PASSKEY, "CALLBACK_TOKEN": CALLBACK_TOKEN, "APP_TOKEN": APP_TOKEN,
        "PUBLIC_URL": PUBLIC_URL, "SUPABASE_URL": SUPABASE_URL, "SUPABASE_KEY": SUPABASE_KEY,
    }
    missing = [name for name, value in needed.items() if not value]
    return jsonify(ok=not missing, missing=missing, test_mode=bool(TEST_AMOUNT),
                   admin_email_set=bool(ADMIN_EMAIL), owner_code_set=bool(OWNER_CODE),
                   gift_codes=len(ACCESS_CODES), job_emails_ready=email_enabled())


# ---------------- Routes: accounts ----------------
@app.post("/signup")
@need_app
def signup():
    b = body()
    name = (b.get("name") or "").strip()
    email = clean_email(b.get("email"))
    password = b.get("password") or ""
    if not (2 <= len(name) <= 60):
        return jsonify(error="Enter your name (2 to 60 letters)."), 400
    if not email:
        return jsonify(error="Enter a valid email address."), 400
    if not (8 <= len(password) <= 100):
        return jsonify(error="Choose a password of at least 8 characters."), 400
    if not b.get("adult"):
        return jsonify(error="You must confirm that you are 18 or older."), 400
    try:
        if count_attempts("signup", "global", 3600) >= 40:
            return jsonify(error="Too many sign-ups right now. Please try again later."), 429
        if db_select("users", {"email": f"eq.{email}", "select": "email"}):
            return jsonify(error="An account with this email already exists. Please sign in."), 409
        log_attempt("signup", "global")
        db_insert("users", {"email": email, "name": name, "pw_hash": generate_password_hash(password),
                            "alerts": bool(b.get("alerts", True)), "created_ts": now()})
        token = make_session(email)
        return jsonify(token=token, me=build_me(email))
    except Exception:
        app.logger.exception("signup failed")
        return jsonify(error="Could not create the account. Please try again."), 502


@app.post("/login")
@need_app
def login():
    b = body()
    email = clean_email(b.get("email"))
    password = b.get("password") or ""
    if not email or not password:
        return jsonify(error="Enter your email and password."), 400
    try:
        if count_attempts("login", email, 900) >= 5:
            return jsonify(error="Too many wrong attempts. Please wait 15 minutes and try again."), 429
        rows = db_select("users", {"email": f"eq.{email}", "select": "email,pw_hash"})
        if not rows or not check_password_hash(rows[0]["pw_hash"], password):
            log_attempt("login", email)
            return jsonify(error="Wrong email or password."), 401
        token = make_session(email)
        return jsonify(token=token, me=build_me(email))
    except Exception:
        app.logger.exception("login failed")
        return jsonify(error="Could not sign in. Please try again."), 502


@app.post("/logout")
@need_app
def logout():
    token = body().get("token") or ""
    if token:
        try:
            db_delete("sessions", {"token": token})
        except Exception:
            pass
    return jsonify(ok=True)


@app.post("/me")
@need_user
def me(email, b):
    return jsonify(build_me(email))


@app.post("/alerts")
@need_user
def alerts(email, b):
    db_update("users", {"email": email}, {"alerts": bool(b.get("alerts"))})
    return jsonify(ok=True)


# ---------------- Routes: payments ----------------
@app.post("/pay")
@need_user
def pay(email, b):
    skill = b.get("skill")
    phone = normalize_phone(b.get("phone"))
    if skill not in PRICES_KES:
        return jsonify(error="Unknown skill."), 400
    if not phone:
        return jsonify(error="Enter a valid Safaricom number, like 0712345678."), 400

    # The price is always decided here, never by the app or the browser.
    amount = int(TEST_AMOUNT) if TEST_AMOUNT.isdigit() else PRICES_KES[skill]

    try:
        owned = entitlements(email)
        if all(s in owned for s in expand(skill)):
            return jsonify(already_paid=True)
        since = now() - 600
        recent = db_select("payments", {"phone": f"eq.{phone}", "created_ts": f"gte.{since}", "select": "checkout_id"})
        if len(recent) >= 3:
            return jsonify(error="Too many attempts. Please wait a few minutes and try again."), 429

        ts, pw = stamp_and_password()
        payload = {
            "BusinessShortCode": STORE_NUMBER, "Password": pw, "Timestamp": ts,
            "TransactionType": "CustomerBuyGoodsOnline", "Amount": amount,
            "PartyA": phone, "PartyB": TILL_NUMBER, "PhoneNumber": phone,
            "CallBackURL": f"{PUBLIC_URL}/cb/{CALLBACK_TOKEN}",
            "AccountReference": "Academy", "TransactionDesc": "Course",
        }
        r = requests.post(
            f"{DARAJA}/mpesa/stkpush/v1/processrequest",
            json=payload, headers={"Authorization": f"Bearer {get_token()}"}, timeout=30,
        )
        data = r.json()
    except Exception:
        app.logger.exception("Could not start STK push")
        return jsonify(error="Could not reach M-Pesa. Please try again."), 502

    if str(data.get("ResponseCode")) != "0":
        app.logger.error("STK push rejected: %s", data)
        return jsonify(error="M-Pesa could not start the payment. Please try again."), 502

    checkout_id = data["CheckoutRequestID"]
    db_insert("payments", {
        "checkout_id": checkout_id, "phone": phone, "skill": skill, "amount": amount,
        "status": "pending", "created_ts": now(), "email": email,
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
@need_app
def status(checkout_id):
    rows = db_select("payments", {"checkout_id": f"eq.{checkout_id}", "select": "*"})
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
                    cur = db_select("payments", {"checkout_id": f"eq.{checkout_id}", "select": "status"})
                    if cur and cur[0]["status"] == "pending":
                        db_update("payments", {"checkout_id": checkout_id}, {"status": "paid", "result_desc": "Paid"})
                else:
                    cur = db_select("payments", {"checkout_id": f"eq.{checkout_id}", "select": "status"})
                    if cur and cur[0]["status"] == "pending":
                        db_update("payments", {"checkout_id": checkout_id},
                                  {"status": "failed", "result_desc": q.get("ResultDesc") or "Payment failed"})
                row = db_select("payments", {"checkout_id": f"eq.{checkout_id}", "select": "*"})[0]
        except Exception:
            app.logger.exception("STK query failed")

    return jsonify(status=row["status"], skill=row["skill"], amount=row["amount"],
                   receipt=row.get("receipt") or "", message=row.get("result_desc") or "")


@app.post("/restore")
@need_user
def restore(email, b):
    phone = normalize_phone(b.get("phone"))
    receipt = (b.get("receipt") or "").strip().upper()
    if not phone or len(receipt) < 8:
        return jsonify(error="Enter the phone number and the M-Pesa confirmation code."), 400
    rows = db_select("payments", {"phone": f"eq.{phone}", "status": "eq.paid", "select": "checkout_id,skill,receipt,email"})
    if not any(r.get("receipt") == receipt for r in rows):
        return jsonify(error="No payment found for that phone number and code."), 404
    # Attach older purchases that were made before accounts existed to this account.
    for r in rows:
        if not r.get("email"):
            db_update("payments", {"checkout_id": r["checkout_id"]}, {"email": email})
    return jsonify(ok=True, me=build_me(email))


@app.post("/redeem")
@need_user
def redeem(email, b):
    """Owner code (everything) or gift code (one skill). Three wrong tries lock it for 30 minutes."""
    code = (b.get("code") or "").strip()
    skill = b.get("skill")
    if count_attempts("code", email, 1800) >= 3:
        return jsonify(error="Too many wrong codes. Please try again in 30 minutes."), 429
    if count_attempts("code", "global", 3600) >= 40:
        return jsonify(error="Code entry is paused for now. Please try again later."), 429
    grant = None
    if code and OWNER_CODE and hmac.compare_digest(code, OWNER_CODE):
        grant = "*"
    elif code and skill in ALL_SKILLS and any(hmac.compare_digest(code, c) for c in ACCESS_CODES):
        grant = skill
    if not grant:
        log_attempt("code", email)
        log_attempt("code", "global")
        left = max(0, 3 - count_attempts("code", email, 1800))
        msg = "That code is not valid." + (f" {left} attempt(s) left." if left else " Locked for 30 minutes.")
        return jsonify(error=msg), 400
    if not all(s in entitlements(email) for s in expand(grant)):
        db_insert("payments", {
            "checkout_id": "gift_" + uid(), "phone": "code", "skill": grant, "amount": 0,
            "status": "paid", "result_desc": "Owner code" if grant == "*" else "Access code",
            "created_ts": now(), "email": email,
        })
    return jsonify(ok=True, me=build_me(email))


# ---------------- Routes: learning ----------------
def owns(email, skill):
    return skill in entitlements(email)


@app.post("/progress")
@need_user
def progress(email, b):
    skill, lesson = b.get("skill"), (b.get("lesson") or "").strip()
    if skill not in ALL_SKILLS or not lesson or len(lesson) > 200:
        return jsonify(error="Bad request."), 400
    if not owns(email, skill):
        return jsonify(error="Unlock this skill first."), 403
    existing = db_select("progress", {"email": f"eq.{email}", "skill": f"eq.{skill}", "lesson": f"eq.{lesson}", "select": "id"})
    if b.get("done"):
        if not existing:
            db_insert("progress", {"id": uid(), "email": email, "skill": skill, "lesson": lesson, "done_ts": now()})
    elif existing:
        db_delete("progress", {"id": existing[0]["id"]})
    return jsonify(ok=True, me=build_me(email))


def valid_quiz(data):
    qs = data.get("questions") if isinstance(data, dict) else None
    if not isinstance(qs, list) or not (3 <= len(qs) <= 10):
        return False
    for q in qs:
        if not isinstance(q, dict) or not isinstance(q.get("q"), str):
            return False
        opts = q.get("options")
        if not isinstance(opts, list) or len(opts) != 4 or not all(isinstance(o, str) for o in opts):
            return False
        if not isinstance(q.get("answer"), int) or not (0 <= q["answer"] <= 3):
            return False
    return True


@app.post("/quiz/get")
@need_user
def quiz_get(email, b):
    skill, level = b.get("skill"), (b.get("level") or "")[:100]
    if skill not in ALL_SKILLS or not owns(email, skill):
        return jsonify(error="Unlock this skill first."), 403
    rows = db_select("quizzes", {"id": f"eq.{skill}|{level}", "select": "data"})
    return jsonify(quiz=json.loads(rows[0]["data"]) if rows else None)


@app.post("/quiz/save")
@need_user
def quiz_save(email, b):
    skill, level, data = b.get("skill"), (b.get("level") or "")[:100], b.get("data")
    if skill not in ALL_SKILLS or not owns(email, skill) or not level:
        return jsonify(error="Not allowed."), 403
    if not valid_quiz(data):
        return jsonify(error="Bad quiz."), 400
    qid = f"{skill}|{level}"
    if not db_select("quizzes", {"id": f"eq.{qid}", "select": "id"}):   # first one wins
        db_insert("quizzes", {"id": qid, "skill": skill, "level": level, "data": json.dumps(data), "ts": now()})
    return jsonify(ok=True)


@app.post("/quiz/submit")
@need_user
def quiz_submit(email, b):
    skill, level = b.get("skill"), (b.get("level") or "")[:100]
    try:
        score, total = int(b.get("score")), int(b.get("total"))
    except (TypeError, ValueError):
        return jsonify(error="Bad request."), 400
    if skill not in ALL_SKILLS or not owns(email, skill) or not level or total < 1 or not (0 <= score <= total):
        return jsonify(error="Not allowed."), 403
    passed = score * 100 >= 70 * total
    db_insert("quiz_results", {"id": uid(), "email": email, "skill": skill, "level": level,
                               "score": score, "total": total, "passed": passed, "ts": now()})
    return jsonify(passed=passed, me=build_me(email))


@app.post("/cert/issue")
@need_user
def cert_issue(email, b):
    skill = b.get("skill")
    lessons, levels = b.get("lessons") or [], b.get("levels") or []
    if skill not in ALL_SKILLS or not owns(email, skill) or not lessons or not levels:
        return jsonify(error="Not allowed."), 403
    existing = db_select("certificates", {"email": f"eq.{email}", "skill": f"eq.{skill}", "select": "*"})
    if existing:
        return jsonify(cert=existing[0], me=build_me(email))
    legal = re.sub(r"\s+", " ", (b.get("legal_name") or "")).strip()
    words = legal.split(" ")
    if not (2 <= len(words) <= 3) or not all(re.fullmatch(r"[A-Za-z][A-Za-z'.\-]{1,29}", w) for w in words):
        return jsonify(error="Enter your two or three legal names as they are on your ID (letters only)."), 400
    done = {r["lesson"] for r in db_select("progress", {"email": f"eq.{email}", "skill": f"eq.{skill}", "select": "lesson"})}
    if not all(l in done for l in lessons):
        return jsonify(error="Finish every lesson first."), 400
    passed = {r["level"] for r in db_select("quiz_results", {"email": f"eq.{email}", "skill": f"eq.{skill}",
                                                            "passed": "eq.true", "select": "level"})}
    if not all(l in passed for l in levels):
        return jsonify(error="Pass every level quiz first."), 400
    cert = {"id": "SA-" + uid()[:8].upper(), "email": email, "name": legal, "skill": skill, "ts": now()}
    db_insert("certificates", cert)
    return jsonify(cert=cert, me=build_me(email))


@app.post("/cert/verify")
@need_app
def cert_verify():
    cid = (body().get("id") or "").strip().upper()
    rows = db_select("certificates", {"id": f"eq.{cid}", "select": "id,name,skill,ts"}) if cid else []
    if not rows:
        return jsonify(error="No certificate with that number."), 404
    return jsonify(cert=rows[0])


@app.post("/lesson/get")
@need_user
def lesson_get(email, b):
    skill, lesson = b.get("skill"), (b.get("lesson") or "")[:200]
    if skill not in ALL_SKILLS or not owns(email, skill):
        return jsonify(error="Unlock this skill first."), 403
    rows = db_select("lessons", {"id": f"eq.{skill}|{lesson}", "select": "text"})
    return jsonify(text=rows[0]["text"] if rows else None)


@app.post("/lesson/save")
@need_user
def lesson_save(email, b):
    skill, lesson, text = b.get("skill"), (b.get("lesson") or "")[:200], b.get("text")
    if skill not in ALL_SKILLS or not owns(email, skill) or not lesson:
        return jsonify(error="Not allowed."), 403
    if not isinstance(text, str) or not (800 <= len(text) <= 20000) or "Assignment" not in text:
        return jsonify(error="Bad lesson."), 400
    lid = f"{skill}|{lesson}"
    if not db_select("lessons", {"id": f"eq.{lid}", "select": "id"}):   # first one wins
        db_insert("lessons", {"id": lid, "skill": skill, "lesson": lesson, "text": text, "ts": now()})
    return jsonify(ok=True)


VIDEO_HOSTS = ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "vimeo.com", "www.vimeo.com")


@app.post("/videos/list")
@need_user
def videos_list(email, b):
    owned = entitlements(email)
    rows = db_select("videos", {"select": "skill,url,title"})
    return jsonify(videos={r["skill"]: {"url": r["url"], "title": r.get("title") or ""} for r in rows if r["skill"] in owned})


# ---------------- Routes: jobs ----------------
@app.post("/jobs/unlock")
@need_user
def jobs_unlock(email, b):
    """Unlocks the job board with a certificate number. A number works for one account only: the one it was issued to."""
    cid = (b.get("cert_id") or "").strip().upper()
    if not cid or len(cid) > 30:
        return jsonify(error="Enter your certificate number, like SA-1A2B3C4D."), 400
    if count_attempts("cert", email, 900) >= 5:
        return jsonify(error="Too many wrong tries. Please wait 15 minutes and try again."), 429
    if db_select("job_access", {"email": f"eq.{email}", "select": "email"}):
        return jsonify(ok=True, me=build_me(email))
    rows = db_select("certificates", {"id": f"eq.{cid}", "select": "id,email"})
    if not rows:
        log_attempt("cert", email)
        return jsonify(error="No certificate with that number."), 404
    if rows[0]["email"] != email:
        log_attempt("cert", email)
        return jsonify(error="This certificate number belongs to a different account, so it cannot be used here."), 403
    if db_select("job_access", {"cert_id": f"eq.{cid}", "select": "email"}):
        return jsonify(error="This certificate number has already been used."), 409
    db_insert("job_access", {"email": email, "cert_id": cid, "ts": now()})
    return jsonify(ok=True, me=build_me(email))


@app.post("/jobs/list")
@need_user
def jobs_list(email, b):
    if not is_admin(email) and not db_select("job_access", {"email": f"eq.{email}", "select": "email"}):
        return jsonify(error="Enter your certificate number to unlock the job board.", needs_certificate=True), 403
    rows = db_select("jobs", {"select": "*", "order": "posted_ts.desc", "limit": 40})
    return jsonify(jobs=rows)


# ---------------- Routes: admin ----------------
def mask_phone(p):
    p = p or ""
    return p[:6] + "****" + p[-2:] if len(p) >= 9 else p


@app.post("/admin/stats")
@need_admin
def admin_stats(email, b):
    pays = db_all("payments", {"select": "checkout_id,phone,skill,amount,status,created_ts,email"})
    users = db_all("users", {"select": "email,name,alerts,created_ts"})
    qr = db_all("quiz_results", {"select": "passed"})
    certs = db_all("certificates", {"select": "id"})
    jobs = db_all("jobs", {"select": "id"})
    t = now()
    real = [p for p in pays if p["status"] == "paid" and p["amount"] > 0]

    def revenue(days):
        return sum(p["amount"] for p in real if t - p["created_ts"] <= days * 86400)

    by = {}
    for p in real:
        d = by.setdefault(p["skill"], {"skill": p["skill"], "sales": 0, "revenue": 0})
        d["sales"] += 1
        d["revenue"] += p["amount"]
    recent = sorted(pays, key=lambda p: p["created_ts"], reverse=True)[:30]
    new_users = sorted(users, key=lambda u: u["created_ts"], reverse=True)[:15]
    return jsonify(
        revenue_total=sum(p["amount"] for p in real), revenue_today=revenue(1),
        revenue_7d=revenue(7), revenue_30d=revenue(30), sales=len(real),
        pending=sum(1 for p in pays if p["status"] == "pending"),
        failed=sum(1 for p in pays if p["status"] == "failed"),
        students=len(users), alerts_on=sum(1 for u in users if u["alerts"]),
        new_students_7d=sum(1 for u in users if t - u["created_ts"] <= 7 * 86400),
        quiz_attempts=len(qr), quiz_passed=sum(1 for r in qr if r["passed"]),
        certificates=len(certs), jobs=len(jobs),
        by_skill=sorted(by.values(), key=lambda d: d["revenue"], reverse=True),
        recent=[{"when": p["created_ts"], "phone": mask_phone(p["phone"]), "skill": p["skill"],
                 "amount": p["amount"], "status": p["status"], "email": p.get("email") or ""} for p in recent],
        new_users=[{"name": u["name"], "email": u["email"], "when": u["created_ts"]} for u in new_users],
        job_emails_ready=email_enabled(),
    )


@app.post("/admin/job")
@need_admin
def admin_job(email, b):
    title = (b.get("title") or "").strip()
    link = (b.get("link") or "").strip()
    if not (3 <= len(title) <= 150) or not re.match(r"^https?://", link) or len(link) > 500:
        return jsonify(error="Enter a title and a link that starts with https://"), 400
    job = {"id": uid(), "title": title, "platform": (b.get("platform") or "").strip()[:60],
           "link": link, "pay": (b.get("pay") or "").strip()[:80],
           "description": (b.get("description") or "").strip()[:600],
           "tags": (b.get("tags") or "").strip()[:100], "posted_ts": now()}
    db_insert("jobs", job)
    queued = 0
    if b.get("notify") and email_enabled():
        users = db_all("users", {"alerts": "eq.true", "select": "email"})
        recipients = [u["email"] for u in users][:250]
        queued = len(recipients)
        threading.Thread(target=send_job_emails, args=(job, recipients), daemon=True).start()
    return jsonify(ok=True, id=job["id"], emails_queued=queued, email_ready=email_enabled())


@app.post("/admin/job/delete")
@need_admin
def admin_job_delete(email, b):
    db_delete("jobs", {"id": b.get("id") or ""})
    return jsonify(ok=True)


@app.post("/admin/quiz/reset")
@need_admin
def admin_quiz_reset(email, b):
    skill, level = b.get("skill"), (b.get("level") or "")[:100]
    db_delete("quizzes", {"id": f"{skill}|{level}"})
    return jsonify(ok=True)


@app.post("/admin/lesson/reset")
@need_admin
def admin_lesson_reset(email, b):
    skill, lesson = b.get("skill"), (b.get("lesson") or "")[:200]
    db_delete("lessons", {"id": f"{skill}|{lesson}"})
    return jsonify(ok=True)


@app.post("/admin/video")
@need_admin
def admin_video(email, b):
    skill = b.get("skill")
    url = (b.get("url") or "").strip()
    host = re.sub(r"^https?://", "", url).split("/")[0].lower()
    if skill not in ALL_SKILLS or not re.match(r"^https://", url) or host not in VIDEO_HOSTS or len(url) > 300:
        return jsonify(error="Use a full https link from YouTube or Vimeo."), 400
    db_delete("videos", {"skill": skill})
    db_insert("videos", {"skill": skill, "url": url, "title": (b.get("title") or "").strip()[:120], "ts": now()})
    return jsonify(ok=True)


@app.post("/admin/video/list")
@need_admin
def admin_video_list(email, b):
    return jsonify(videos=db_select("videos", {"select": "skill,url,title"}))


@app.post("/admin/video/delete")
@need_admin
def admin_video_delete(email, b):
    db_delete("videos", {"skill": b.get("skill") or ""})
    return jsonify(ok=True)
