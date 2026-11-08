"""
KCSE Revision Hub — backend service.
Runs on Render. All secrets come from Render's Environment settings.
Uses Safaricom Daraja API (STK Push) for M-Pesa payments.
"""
import base64, hashlib, hmac, json, os, re, secrets, time, uuid
from datetime import datetime
from functools import wraps
import requests
from flask import Flask, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)

def env(k, default=""):
    return os.environ.get(k, default).strip()

# ---- Secrets (set these in Render Environment) ----
APP_TOKEN          = env("APP_TOKEN")
SUPABASE_URL       = env("SUPABASE_URL").rstrip("/")
SUPABASE_KEY       = env("SUPABASE_KEY")
DARAJA_CONSUMER_KEY    = env("DARAJA_CONSUMER_KEY")
DARAJA_CONSUMER_SECRET = env("DARAJA_CONSUMER_SECRET")
DARAJA_SHORTCODE   = env("DARAJA_SHORTCODE")       # paybill or till
DARAJA_PASSKEY     = env("DARAJA_PASSKEY")
DARAJA_CALLBACK    = env("DARAJA_CALLBACK_URL")    # e.g. https://yourapp.onrender.com/pay/callback
ADMIN_EMAIL        = env("ADMIN_EMAIL").lower()
BREVO_API_KEY      = env("BREVO_API_KEY")
MAIL_FROM          = env("MAIL_FROM")
MAIL_FROM_NAME     = env("MAIL_FROM_NAME", "KCSE Revision Hub")
APP_URL            = env("APP_URL")
TEST_AMOUNT        = env("TEST_AMOUNT")   # set "1" while testing

DARAJA_BASE = "https://api.safaricom.co.ke"   # live
# DARAJA_BASE = "https://sandbox.safaricom.co.ke"  # sandbox (testing)

# ---- KCSE paper prices ----
PRICES = {"past": 200, "prediction": 450}
BUNDLE_ALL_KES = 3500

def price_of(item_key):
    if item_key == "BUNDLE::all":
        return BUNDLE_ALL_KES
    parts = item_key.split("::")
    if len(parts) == 2:
        _, ptype = parts
        return PRICES.get(ptype, 0)
    return 0

# ---- Supabase helpers ----
def db_headers():
    return {"apikey": SUPABASE_KEY, "Content-Type": "application/json",
            "Authorization": f"Bearer {SUPABASE_KEY}"}

def _url(table):
    return f"{SUPABASE_URL}/rest/v1/{table}"

def db_select(table, params=None):
    r = requests.get(_url(table), headers=db_headers(), params=params or {}, timeout=15)
    r.raise_for_status(); return r.json()

def db_insert(table, row):
    r = requests.post(_url(table), headers=db_headers(), json=row, timeout=15)
    r.raise_for_status()

def db_update(table, match, fields):
    params = {k: f"eq.{v}" for k, v in match.items()}
    r = requests.patch(_url(table), headers=db_headers(), params=params, json=fields, timeout=15)
    r.raise_for_status()

def now(): return int(time.time())
def uid(): return uuid.uuid4().hex

# ---- Auth helpers ----
def authorized():
    sent = request.headers.get("X-App-Token", "")
    return bool(APP_TOKEN and hmac.compare_digest(sent, APP_TOKEN))

def need_app(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not authorized():
            return jsonify(error="unauthorized"), 401
        return fn(*a, **kw)
    return wrapper

def body(): return request.get_json(silent=True) or {}

def normalize_phone(raw):
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 10 and digits.startswith("0"):
        digits = "254" + digits[1:]
    elif len(digits) == 9 and digits[0] in "17":
        digits = "254" + digits
    return digits if re.fullmatch(r"254[17]\d{8}", digits) else None

# ---- Token helpers ----
def make_token(user_id):
    raw = secrets.token_hex(32)
    hashed = hashlib.sha256(raw.encode()).hexdigest()
    db_insert("kcse_tokens", {"id": uid(), "user_id": user_id,
                               "token_hash": hashed, "created_at": now()})
    return raw

def resolve_token(raw):
    if not raw: return None
    hashed = hashlib.sha256(raw.encode()).hexdigest()
    rows = db_select("kcse_tokens", {"token_hash": f"eq.{hashed}", "select": "user_id"})
    if not rows: return None
    rows2 = db_select("kcse_users", {"id": f"eq.{rows[0]['user_id']}"})
    return rows2[0] if rows2 else None

def user_from_body():
    return resolve_token(body().get("token", ""))

def owned_items(user):
    rows = db_select("kcse_purchases", {"user_id": f"eq.{user['id']}", "select": "item_key"})
    return [r["item_key"] for r in rows]

def user_dict(user, token=None):
    d = {"id": user["id"], "name": user["name"], "email": user["email"],
         "is_admin": user["email"].lower() == ADMIN_EMAIL,
         "owned": owned_items(user)}
    if token:
        d["token"] = token
    return d

# ---- Email ----
def send_email(to_email, to_name, subject, html):
    if not BREVO_API_KEY: return
    try:
        requests.post("https://api.brevo.com/v3/smtp/email",
                      headers={"api-key": BREVO_API_KEY, "Content-Type": "application/json"},
                      json={"sender": {"name": MAIL_FROM_NAME, "email": MAIL_FROM},
                            "to": [{"email": to_email, "name": to_name}],
                            "subject": subject, "htmlContent": html}, timeout=15)
    except Exception:
        pass

# ---- Daraja helpers ----
def daraja_token():
    creds = base64.b64encode(f"{DARAJA_CONSUMER_KEY}:{DARAJA_CONSUMER_SECRET}".encode()).decode()
    r = requests.get(f"{DARAJA_BASE}/oauth/v1/generate?grant_type=client_credentials",
                     headers={"Authorization": f"Basic {creds}"}, timeout=15)
    r.raise_for_status()
    return r.json()["access_token"]

def daraja_password():
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    raw = f"{DARAJA_SHORTCODE}{DARAJA_PASSKEY}{ts}"
    pwd = base64.b64encode(raw.encode()).decode()
    return pwd, ts

def stk_push(phone, amount, item_key, account_ref):
    token = daraja_token()
    password, timestamp = daraja_password()
    amount = int(TEST_AMOUNT) if TEST_AMOUNT else int(amount)
    payload = {
        "BusinessShortCode": DARAJA_SHORTCODE,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": "CustomerPayBillOnline",
        "Amount": amount,
        "PartyA": phone,
        "PartyB": DARAJA_SHORTCODE,
        "PhoneNumber": phone,
        "CallBackURL": DARAJA_CALLBACK or "https://example.com/callback",
        "AccountReference": account_ref[:12],
        "TransactionDesc": f"KCSE {item_key[:20]}",
    }
    r = requests.post(f"{DARAJA_BASE}/mpesa/stkpush/v1/processrequest",
                      headers={"Authorization": f"Bearer {token}",
                               "Content-Type": "application/json"},
                      json=payload, timeout=30)
    return r.json()

# ===================================================================
# Auth endpoints
# ===================================================================

@app.route("/auth/register", methods=["POST"])
@need_app
def auth_register():
    b = body()
    name  = (b.get("name") or "").strip()
    email = (b.get("email") or "").strip().lower()
    pw    = b.get("password", "")
    if not name or not email or not pw:
        return jsonify(error="Name, email and password are required."), 400
    if len(pw) < 8:
        return jsonify(error="Password must be at least 8 characters."), 400
    if db_select("kcse_users", {"email": f"eq.{email}"}):
        return jsonify(error="An account with that email already exists."), 409
    user_id = uid()
    db_insert("kcse_users", {"id": user_id, "name": name, "email": email,
                              "pw_hash": generate_password_hash(pw), "created_at": now()})
    user  = db_select("kcse_users", {"id": f"eq.{user_id}"})[0]
    token = make_token(user_id)
    send_email(email, name, f"Welcome to {MAIL_FROM_NAME}",
               f"<p>Hi {name},</p><p>Your account is ready. Visit {APP_URL} to browse papers.</p>")
    return jsonify(token=token, user=user_dict(user, token))

@app.route("/auth/login", methods=["POST"])
@need_app
def auth_login():
    b = body()
    email = (b.get("email") or "").strip().lower()
    pw    = b.get("password", "")
    rows  = db_select("kcse_users", {"email": f"eq.{email}"})
    if not rows or not check_password_hash(rows[0]["pw_hash"], pw):
        return jsonify(error="Wrong email or password."), 401
    user  = rows[0]
    token = make_token(user["id"])
    return jsonify(token=token, user=user_dict(user, token))

@app.route("/auth/me", methods=["POST"])
@need_app
def auth_me():
    user = user_from_body()
    if not user: return jsonify(error="Not signed in."), 401
    return jsonify(user=user_dict(user))

# ===================================================================
# Payment endpoints
# ===================================================================

@app.route("/pay/initiate", methods=["POST"])
@need_app
def pay_initiate():
    b    = body()
    user = user_from_body()
    if not user: return jsonify(error="Not signed in."), 401
    item  = b.get("item", "")
    kes   = price_of(item)
    if kes == 0:
        return jsonify(error=f"Unknown item: '{item}'."), 400
    phone = normalize_phone(b.get("phone", ""))
    if not phone:
        return jsonify(error="Enter a valid Safaricom number (e.g. 0712345678)."), 400
    # Send STK push via Daraja
    try:
        d = stk_push(phone, kes, item, "KCSEPapers")
    except Exception as e:
        return jsonify(error=f"Could not reach M-Pesa: {e}"), 502

    # ResponseCode "0" means prompt sent successfully
    if str(d.get("ResponseCode", "")) == "0":
        checkout_id = d.get("CheckoutRequestID", "")
        db_insert("kcse_pending", {"id": uid(), "user_id": user["id"], "item_key": item,
                                    "ref": checkout_id, "kes": kes, "created_at": now()})
        return jsonify(ok=True, ref=checkout_id)

    err = d.get("errorMessage") or d.get("ResponseDescription") or "M-Pesa error. Try again."
    return jsonify(error=err), 400

@app.route("/pay/callback", methods=["POST"])
def pay_callback():
    """Daraja sends payment result here automatically."""
    try:
        data   = request.get_json(silent=True) or {}
        result = data.get("Body", {}).get("stkCallback", {})
        code   = result.get("ResultCode")
        checkout_id = result.get("CheckoutRequestID", "")
        if str(code) == "0":
            # Payment successful — find pending row and grant access
            rows = db_select("kcse_pending", {"ref": f"eq.{checkout_id}", "done": "eq.false"})
            if rows:
                row = rows[0]
                db_insert("kcse_purchases", {"id": uid(), "user_id": row["user_id"],
                                              "item_key": row["item_key"], "created_at": now()})
                db_update("kcse_pending", {"ref": checkout_id}, {"done": True})
    except Exception:
        pass
    return jsonify(ResultCode=0, ResultDesc="Accepted")

@app.route("/pay/verify", methods=["POST"])
@need_app
def pay_verify():
    """Manual verify — user confirms after entering PIN."""
    b    = body()
    user = user_from_body()
    if not user: return jsonify(error="Not signed in."), 401
    item = b.get("item", "")
    # Check if callback already granted access
    if item in owned_items(user):
        return jsonify(ok=True, user=user_dict(user))
    # Query Daraja for STK status
    rows = db_select("kcse_pending", {"user_id": f"eq.{user['id']}", "item_key": f"eq.{item}",
                                       "done": "eq.false"})
    if not rows:
        # Already done via callback
        return jsonify(ok=True, user=user_dict(user))
    checkout_id = rows[0].get("ref", "")
    if checkout_id:
        try:
            token = daraja_token()
            password, timestamp = daraja_password()
            r = requests.post(f"{DARAJA_BASE}/mpesa/stkpushquery/v1/query",
                              headers={"Authorization": f"Bearer {token}",
                                       "Content-Type": "application/json"},
                              json={"BusinessShortCode": DARAJA_SHORTCODE,
                                    "Password": password,
                                    "Timestamp": timestamp,
                                    "CheckoutRequestID": checkout_id}, timeout=20)
            d = r.json()
            if str(d.get("ResultCode", "")) != "0":
                return jsonify(error="Payment not confirmed yet. Wait a moment and try again."), 402
        except Exception:
            pass
    # Grant access
    db_insert("kcse_purchases", {"id": uid(), "user_id": user["id"],
                                  "item_key": item, "created_at": now()})
    db_update("kcse_pending", {"user_id": user["id"], "item_key": item}, {"done": True})
    send_email(user["email"], user["name"], "Your KCSE papers are ready",
               f"<p>Hi {user['name']},</p><p>Payment confirmed! "
               f"Sign in at {APP_URL} and go to My Downloads.</p>")
    return jsonify(ok=True, user=user_dict(user))

# ===================================================================
# Store / download
# ===================================================================

@app.route("/store/download", methods=["POST"])
@need_app
def store_download():
    b    = body()
    user = user_from_body()
    if not user: return jsonify(error="Not signed in."), 401
    item = b.get("item", "")
    if item not in owned_items(user):
        return jsonify(error="You have not purchased this item."), 403
    rows = db_select("kcse_papers", {"item_key": f"eq.{item}", "select": "download_url"})
    if not rows or not rows[0].get("download_url"):
        return jsonify(error="Download not ready yet. Contact support."), 404
    return jsonify(url=rows[0]["download_url"])

# ===================================================================
# Admin
# ===================================================================

@app.route("/admin/paper/save", methods=["POST"])
@need_app
def admin_paper_save():
    user = user_from_body()
    if not user or user["email"].lower() != ADMIN_EMAIL:
        return jsonify(error="Admin only."), 403
    b = body()
    item_key     = b.get("item_key", "")
    download_url = b.get("download_url", "")
    if not item_key or not download_url:
        return jsonify(error="item_key and download_url required."), 400
    if db_select("kcse_papers", {"item_key": f"eq.{item_key}"}):
        db_update("kcse_papers", {"item_key": item_key}, {"download_url": download_url})
    else:
        db_insert("kcse_papers", {"id": uid(), "item_key": item_key,
                                   "download_url": download_url, "created_at": now()})
    return jsonify(ok=True)

# ===================================================================
# Health
# ===================================================================

@app.route("/health")
def health():
    return jsonify(ok=True, service="KCSE Revision Hub")

if __name__ == "__main__":
    app.run(debug=False)
