"""
KCSE Revision Hub — revision papers selling site.
M-Pesa payments only. Professional education layout.
"""
import streamlit as st
import requests

st.set_page_config(page_title="KCSE Revision Hub", page_icon="📚", layout="centered")

def get_secret(k):
    try: return st.secrets.get(k, "")
    except: return ""

PAYMENT_URL = get_secret("PAYMENT_URL").rstrip("/")
APP_TOKEN   = get_secret("APP_TOKEN")

ss = st.session_state
for _k, _v in {"page": "home", "me": None, "token": None,
               "subject": None, "paper_type": None, "return_to": None,
               "_token_loaded": False}.items():
    ss.setdefault(_k, _v)

# Restore token from query params
if not ss._token_loaded:
    ss._token_loaded = True
    saved_token = st.query_params.get("_t", "")
    if saved_token and not ss.token and PAYMENT_URL:
        try:
            r = requests.post(f"{PAYMENT_URL}/me",
                              json={"token": saved_token},
                              headers={"X-App-Token": APP_TOKEN}, timeout=15)
            d = r.json()
            if r.status_code == 200 and d.get("me"):
                ss.token = saved_token
                ss.me = d["me"]
        except Exception:
            pass

# ── Data ─────────────────────────────────────────────────────────────
SUBJECTS = [
    "Mathematics", "English", "Kiswahili",
    "Biology", "Chemistry", "Physics",
    "History & Government", "Geography", "CRE",
    "Business Studies", "Agriculture", "Computer Studies",
]
EMOJI = {
    "Mathematics": "🔢", "English": "📝", "Kiswahili": "🗣️",
    "Biology": "🧬", "Chemistry": "⚗️", "Physics": "⚡",
    "History & Government": "🏛️", "Geography": "🌍", "CRE": "✝️",
    "Business Studies": "💼", "Agriculture": "🌱", "Computer Studies": "💻",
}
PAPERS = {
    "Mathematics":          ["Paper 1", "Paper 2"],
    "English":              ["Paper 1 (Comprehension)", "Paper 2 (Grammar & Oral)", "Paper 3 (Essay)"],
    "Kiswahili":            ["Karatasi 1 (Ufahamu)", "Karatasi 2 (Lugha & Insha)", "Karatasi 3 (Fasihi)"],
    "Biology":              ["Paper 1 (Theory)", "Paper 2 (Theory)", "Paper 3 (Practical)"],
    "Chemistry":            ["Paper 1 (Theory)", "Paper 2 (Theory)", "Paper 3 (Practical)"],
    "Physics":              ["Paper 1 (Theory)", "Paper 2 (Theory)", "Paper 3 (Practical)"],
    "History & Government": ["Paper 1 (Kenya History)", "Paper 2 (Africa & World)"],
    "Geography":            ["Paper 1 (Physical)", "Paper 2 (Human)"],
    "CRE":                  ["Paper 1 (Old Testament)", "Paper 2 (New Testament)"],
    "Business Studies":     ["Paper 1 (Commerce)", "Paper 2 (Accounting)"],
    "Agriculture":          ["Paper 1 (Theory)", "Paper 2 (Theory)", "Paper 3 (Practical)"],
    "Computer Studies":     ["Paper 1 (Theory)", "Paper 2 (Practical)"],
}
PAPER_TYPES = {
    "prediction": "Ongoing 2026 KCSE Papers",
    "past":       "Past Papers (2015 – 2026)",
}
PRICES = {"past": 200, "prediction": 450}
BUNDLE_KES = 3500

# ── Helpers ───────────────────────────────────────────────────────────
def go(page):
    ss.page = page
    st.rerun()

def signed_in():
    return bool(ss.token and ss.me)

def api(method, path, payload=None):
    bod = dict(payload or {})
    if ss.token:
        bod["token"] = ss.token
    if not PAYMENT_URL:
        return 0, {"error": "Service not connected."}
    try:
        r = requests.request(
            method, f"{PAYMENT_URL}{path}",
            json=bod if method == "POST" else None,
            headers={"X-App-Token": APP_TOKEN},
            timeout=90
        )
        return r.status_code, (r.json() if r.content else {})
    except Exception as e:
        return 0, {"error": f"Could not reach the service: {e}"}

def owned_items():
    return (ss.me or {}).get("skills", [])

def owned(item_key):
    return item_key in owned_items()

def fmt_kes(v): return f"KES {v:,}"

# ── Global styles ─────────────────────────────────────────────────────
st.markdown("""
<style>
/* Clean professional education theme */
[data-testid="stAppViewContainer"] > .main { background: #F0F4FF; }
[data-testid="stHeader"] { background: #1E3A8A !important; }

h1 { color: #1E3A8A !important; font-weight: 800 !important; }
h2 { color: #1E40AF !important; font-weight: 700 !important; }
h3 { color: #1D4ED8 !important; font-weight: 600 !important; }

/* Nav bar buttons — pill style */
div[data-testid="stHorizontalBlock"] > div > div > div > button {
    border-radius: 24px !important;
    font-weight: 700 !important;
    font-size: 13px !important;
    padding: 8px 4px !important;
    border: 2px solid #CBD5E1 !important;
    background: #fff !important;
    color: #1E3A8A !important;
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
}
div[data-testid="stHorizontalBlock"] > div > div > div > button:hover {
    background: #EFF6FF !important;
    border-color: #2563EB !important;
    color: #1D4ED8 !important;
}

/* Subject cards */
.subj-card {
    background: #fff;
    border: 1px solid #BFDBFE;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 10px;
    box-shadow: 0 1px 4px rgba(30,58,138,0.07);
}
.badge-past {
    background: #EFF6FF; color: #1D4ED8;
    border-radius: 20px; padding: 3px 12px;
    font-size: 12px; font-weight: 700;
    display: inline-block; margin-bottom: 6px;
}
.badge-2026 {
    background: #FEF3C7; color: #92400E;
    border-radius: 20px; padding: 3px 12px;
    font-size: 12px; font-weight: 700;
    display: inline-block; margin-bottom: 6px;
}
.hero {
    background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 60%, #3B82F6 100%);
    border-radius: 20px;
    padding: 32px 24px 28px;
    color: white;
    text-align: center;
    margin-bottom: 24px;
    box-shadow: 0 4px 20px rgba(37,99,235,0.3);
}
.stat-pill {
    background: rgba(255,255,255,0.18);
    border-radius: 30px;
    padding: 6px 18px;
    display: inline-block;
    margin: 4px 4px;
    font-size: 13px;
    font-weight: 600;
}
.section-label {
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.5px;
    text-transform: uppercase;
    color: #64748B;
    margin: 20px 0 8px;
}
</style>
""", unsafe_allow_html=True)

# ── Nav bar ───────────────────────────────────────────────────────────
def nav_bar():
    c1, c2, c3, c4 = st.columns(4)
    if c1.button("🏠 Home",      key="nb1", use_container_width=True): go("home")
    if c2.button("📚 Papers",    key="nb2", use_container_width=True): go("papers")
    if c3.button("⬇️ Downloads", key="nb3", use_container_width=True): go("library")
    if c4.button("👤 Account",   key="nb4", use_container_width=True): go("account")
    st.divider()

# ── M-Pesa payment box ────────────────────────────────────────────────
def payment_box(item_key, kes):
    if not PAYMENT_URL:
        st.info("Payments not connected yet.")
        return
    if not signed_in():
        st.warning("Please sign in to pay.")
        if st.button("Sign in / Register", key=f"si_{item_key}", type="primary", use_container_width=True):
            ss.return_to = ss.page; go("account")
        return

    st.markdown("### 💳 Pay with M-Pesa")
    st.markdown(f"**Amount: {fmt_kes(kes)}**")

    with st.form(key=f"form_{item_key}"):
        phone = st.text_input("Your Safaricom number", placeholder="e.g. 0712 345 678")
        sent = st.form_submit_button(f"📲 Send M-Pesa prompt — {fmt_kes(kes)}", type="primary", use_container_width=True)

    if sent:
        clean_phone = phone.strip()
        if not clean_phone:
            st.warning("Enter your M-Pesa phone number.")
        else:
            with st.spinner("Sending M-Pesa prompt to your phone…"):
                code, d = api("POST", "/pay", {"skill": item_key, "phone": clean_phone})
            if code == 200 and d.get("checkout_id"):
                st.success("✅ M-Pesa prompt sent! Enter your PIN on your phone.")
                st.info("After entering your PIN, click **Confirm payment** below.")
                ss[f"checkout_{item_key}"] = d["checkout_id"]
                ss[f"pending_{item_key}"] = True
                st.rerun()
            elif d.get("already_paid"):
                st.success("✅ Already paid! Go to Downloads.")
            else:
                st.error(d.get("error", "Could not send prompt. Try again."))

    if ss.get(f"pending_{item_key}"):
        st.info("✅ Prompt sent — enter your PIN on your phone, then confirm below.")
        checkout_id = ss.get(f"checkout_{item_key}", "")
        if st.button("✅ Confirm payment", key=f"conf_{item_key}", type="primary", use_container_width=True):
            with st.spinner("Verifying…"):
                code, d = api("GET", f"/status/{checkout_id}")
            if code == 200 and d.get("status") == "paid":
                st.success("🎉 Payment confirmed! Go to Downloads to get your papers.")
                ss[f"pending_{item_key}"] = False
                # Refresh user profile to get new owned items
                c2, d2 = api("POST", "/me", {})
                if c2 == 200 and d2.get("me"):
                    ss.me = d2["me"]
                st.rerun()
            elif code == 200 and d.get("status") == "pending":
                st.warning("Payment not confirmed yet. Wait a moment and try again.")
            else:
                st.error(d.get("message") or d.get("error") or "Could not verify. Try again.")

# ── Home page ─────────────────────────────────────────────────────────
def home_page():
    nav_bar()

    # Hero banner
    st.markdown("""
    <div class="hero">
        <div style="font-size:40px;margin-bottom:8px">📚</div>
        <h1 style="color:white;font-size:28px;margin:0 0 10px;font-weight:800">
            KCSE Revision Hub
        </h1>
        <p style="margin:0 0 14px;font-size:15px;opacity:0.9">
            Kenya's trusted source for KCSE revision papers
        </p>
        <div>
            <span class="stat-pill">📅 2015 – 2026</span>
            <span class="stat-pill">📖 12 Subjects</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # What we offer
    st.markdown('<p class="section-label">What we offer</p>', unsafe_allow_html=True)
    col_a, col_b = st.columns(2)
    with col_a:
        with st.container(border=True):
            st.markdown("#### 🔥 2026 KCSE Papers")
            st.markdown("**KES 450** per subject")
            st.caption("🏆 Most in demand · Ongoing 2026 prediction papers")
    with col_b:
        with st.container(border=True):
            st.markdown("#### 📄 Past Papers")
            st.markdown("**KES 200** per subject")
            st.caption("2015–2026 · All papers included")

    # Popular subjects
    st.markdown('<p class="section-label">Popular subjects</p>', unsafe_allow_html=True)
    hot = ["Mathematics", "Biology", "Chemistry", "Physics", "English", "Kiswahili"]
    cols = st.columns(3)
    for i, subj in enumerate(hot):
        with cols[i % 3]:
            with st.container(border=True):
                st.markdown(f"**{EMOJI[subj]} {subj}**")
                st.caption(f"{len(PAPERS[subj])} papers · From {fmt_kes(PRICES['past'])}")
                if st.button("Open →", key=f"h_{subj}", use_container_width=True):
                    ss.subject = subj; go("subject")

    # Bundle
    st.markdown('<p class="section-label">Best value</p>', unsafe_allow_html=True)
    with st.container(border=True):
        c1, c2 = st.columns([3, 1])
        with c1:
            st.markdown("#### 🎁 Full Bundle — All 12 Subjects")
            st.markdown(f"**{fmt_kes(BUNDLE_KES)}** · Save over KES 1,900")
            st.caption("Past Papers + Ongoing 2026 KCSE Papers for every subject")
        with c2:
            if st.button("Buy all", key="home_bundle", type="primary", use_container_width=True):
                go("bundle")

    # All subjects grid
    st.markdown('<p class="section-label">All 12 subjects</p>', unsafe_allow_html=True)
    cols2 = st.columns(3)
    for i, subj in enumerate(SUBJECTS):
        if cols2[i % 3].button(f"{EMOJI[subj]} {subj}", key=f"all_{subj}", use_container_width=True):
            ss.subject = subj; go("subject")

    # Footer
    st.markdown("---")
    st.caption("📚 KCSE Revision Hub · M-Pesa payments · Download instantly after payment")

# ── Papers listing ────────────────────────────────────────────────────
def papers_page():
    nav_bar()
    st.markdown("## 📚 All Subjects")
    for subj in SUBJECTS:
        with st.expander(f"{EMOJI[subj]} {subj} — {len(PAPERS[subj])} papers"):
            for p in PAPERS[subj]:
                st.markdown(f"- {p}")
            c1, c2 = st.columns(2)
            if c1.button(f"Past Papers · {fmt_kes(PRICES['past'])}", key=f"pp_{subj}", use_container_width=True):
                ss.subject = subj; ss.paper_type = "past"; go("buy")
            if c2.button(f"2026 Papers · {fmt_kes(PRICES['prediction'])}", key=f"pr_{subj}", use_container_width=True):
                ss.subject = subj; ss.paper_type = "prediction"; go("buy")

# ── Subject page ──────────────────────────────────────────────────────
def subject_page():
    nav_bar()
    subj = ss.get("subject", "")
    if not subj: go("papers"); return
    if st.button("← Back", key="subj_back"): go("papers")
    st.markdown(f"## {EMOJI.get(subj,'📄')} {subj}")

    with st.container(border=True):
        st.markdown("**Papers included in each set:**")
        for p in PAPERS.get(subj, []):
            st.markdown(f"- {p}")

    st.markdown("---")
    for ptype, label in PAPER_TYPES.items():
        kes = PRICES[ptype]
        item_key = f"{subj}::{ptype}"
        with st.container(border=True):
            badge = "badge-past" if ptype == "past" else "badge-2026"
            st.markdown(f'<span class="{badge}">{label}</span>', unsafe_allow_html=True)
            st.markdown(f"**{fmt_kes(kes)}**")
            if owned(item_key):
                st.success("✅ Purchased")
                if st.button("⬇️ Download", key=f"dl_{item_key}", type="primary", use_container_width=True):
                    ss.dl_item = item_key; go("library")
            else:
                if st.button(f"Buy — {fmt_kes(kes)}", key=f"buy_{item_key}", type="primary", use_container_width=True):
                    ss.subject = subj; ss.paper_type = ptype; go("buy")

# ── Buy page ──────────────────────────────────────────────────────────
def buy_page():
    nav_bar()
    subj  = ss.get("subject", "")
    ptype = ss.get("paper_type", "past")
    if not subj: go("papers"); return
    if st.button("← Back", key="buy_back"): go("subject")

    label    = PAPER_TYPES[ptype]
    kes      = PRICES[ptype]
    item_key = f"{subj}::{ptype}"

    st.markdown(f"## {EMOJI.get(subj,'📄')} {subj}")
    st.markdown(f"**{label}**")
    st.caption(f"Includes: {', '.join(PAPERS.get(subj, []))}")
    st.divider()

    if owned(item_key):
        st.success("You already own this. Go to Downloads.")
        if st.button("⬇️ My Downloads", type="primary", use_container_width=True): go("library")
        return
    payment_box(item_key, kes)

# ── Bundle page ───────────────────────────────────────────────────────
def bundle_page():
    nav_bar()
    if st.button("← Back", key="bun_back"): go("home")
    st.markdown("## 🎁 Full Bundle — All 12 Subjects")
    st.markdown(
        "**Past Papers (2015–2026)** + **Ongoing 2026 KCSE Papers** for all 12 subjects.\n\n"
        f"**{fmt_kes(BUNDLE_KES)}** — save over KES 1,900 vs buying separately."
    )
    if owned("BUNDLE::all"):
        st.success("You own the full bundle! Go to Downloads.")
        if st.button("⬇️ My Downloads", type="primary", use_container_width=True): go("library")
        return
    payment_box("BUNDLE::all", BUNDLE_KES)

# ── Library ───────────────────────────────────────────────────────────
def library_page():
    nav_bar()
    st.markdown("## ⬇️ My Downloads")
    if not PAYMENT_URL:
        st.info("Accounts not connected yet."); return
    if not signed_in():
        st.info("Sign in to see your purchased papers.")
        if st.button("Sign in", type="primary"): go("account")
        return
    items = owned_items()
    if not items:
        st.info("No purchases yet.")
        if st.button("Browse papers", type="primary"): go("papers")
        return
    for item in items:
        parts = item.split("::")
        if len(parts) == 2:
            subj, ptype = parts
            label = PAPER_TYPES.get(ptype, ptype)
            with st.container(border=True):
                col_l, col_r = st.columns([3, 1])
                col_l.markdown(f"**{EMOJI.get(subj,'📄')} {subj}**")
                col_l.caption(label)
                if col_r.button("⬇️ Get", key=f"dl_{item}", use_container_width=True, type="primary"):
                    with st.spinner("Getting link…"):
                        code, d = api("POST", "/store/download", {"item": item})
                    if code == 200 and d.get("url"):
                        st.markdown(f"[📄 Click here to download]({d['url']})")
                    else:
                        st.error(d.get("error", "Link not ready. Contact support."))

# ── Account page ──────────────────────────────────────────────────────
def account_page():
    nav_bar()
    st.markdown("## 👤 Account")
    if not PAYMENT_URL:
        st.info("Accounts not connected yet."); return
    if signed_in():
        st.success(f"Signed in as **{ss.me.get('name') or ss.me.get('email','')}**")
        st.caption(ss.me.get('email',''))
        if st.button("Sign out", key="signout"):
            ss.token = None; ss.me = None
            st.query_params.clear()
            go("home")
        return
    t1, t2 = st.tabs(["Sign in", "Register"])
    with t1:
        em = st.text_input("Email", key="si_em")
        pw = st.text_input("Password", type="password", key="si_pw")
        if st.button("Sign in", key="si_btn", type="primary", use_container_width=True):
            with st.spinner("Signing in…"):
                code, d = api("POST", "/login", {"email": em, "password": pw})
            if code == 200 and d.get("token"):
                ss.token = d["token"]; ss.me = d.get("me", {})
                st.query_params["_t"] = d["token"]
                go(ss.get("return_to") or "home")
            else:
                st.error(d.get("error", "Sign in failed."))
    with t2:
        nm  = st.text_input("Your name", key="su_nm")
        em2 = st.text_input("Email", key="su_em")
        pw2 = st.text_input("Password (min 8 characters)", type="password", key="su_pw")
        pw3 = st.text_input("Repeat password", type="password", key="su_pw2")
        if st.button("Create account", key="su_btn", type="primary", use_container_width=True):
            if pw2 != pw3: st.error("Passwords do not match.")
            elif len(pw2) < 8: st.error("Password too short.")
            else:
                with st.spinner("Creating account…"):
                    code, d = api("POST", "/signup", {"name": nm, "email": em2, "password": pw2, "adult": True})
                if code == 200 and d.get("token"):
                    ss.token = d["token"]; ss.me = d.get("me", {})
                    st.query_params["_t"] = d["token"]
                    go("home")
                else:
                    st.error(d.get("error", "Registration failed."))

# ── Router ────────────────────────────────────────────────────────────
page = ss.page
if   page == "papers":  papers_page()
elif page == "subject": subject_page()
elif page == "buy":     buy_page()
elif page == "bundle":  bundle_page()
elif page == "library": library_page()
elif page == "account": account_page()
else:                   home_page()
