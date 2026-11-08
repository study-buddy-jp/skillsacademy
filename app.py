"""
KCSE Revision Hub — revision papers and 2026 prediction papers selling site.
Payments via M-Pesa (Paystack STK push), accounts on Render + Supabase.
"""
import streamlit as st
import requests
import json

st.set_page_config(page_title="KCSE Revision Hub", page_icon="📚", layout="centered")

APP_NAME = "KCSE papers 2026"

# ---------- Secrets ----------
def get_secret(k):
    try:
        return st.secrets.get(k, "")
    except Exception:
        return ""

PAYMENT_URL = get_secret("PAYMENT_URL").rstrip("/")
APP_TOKEN   = get_secret("APP_TOKEN")

ss = st.session_state
for _k, _v in {
    "page": "home", "me": None, "token": None,
    "flash": None, "store": None,
}.items():
    ss.setdefault(_k, _v)

# ---------- Subjects & papers ----------
SUBJECTS = [
    "Mathematics", "English", "Kiswahili",
    "Biology", "Chemistry", "Physics",
    "History & Government", "Geography", "CRE",
    "Business Studies", "Agriculture", "Computer Studies",
]

# Papers available per subject
PAPER_TYPES = {
    "past":       "Past Papers (2015 – 2024)",
    "prediction": "KCSE 2026 Papers",
}

PRICES = {   # KES
    "past":       200,
    "prediction": 450,
}

EMOJI = {
    "Mathematics": "🔢", "English": "📝", "Kiswahili": "🗣️",
    "Biology": "🧬", "Chemistry": "⚗️", "Physics": "⚡",
    "History & Government": "🏛️", "Geography": "🌍", "CRE": "✝️",
    "Business Studies": "💼", "Agriculture": "🌱", "Computer Studies": "💻",
}

# Papers per subject
PAPERS = {
    "Mathematics":           ["Paper 1", "Paper 2"],
    "English":               ["Paper 1 (Comprehension)", "Paper 2 (Grammar & Oral)", "Paper 3 (Essay)"],
    "Kiswahili":             ["Karatasi 1 (Ufahamu)", "Karatasi 2 (Lugha & Insha)", "Karatasi 3 (Fasihi)"],
    "Biology":               ["Paper 1 (Theory)", "Paper 2 (Theory)", "Paper 3 (Practical)"],
    "Chemistry":             ["Paper 1 (Theory)", "Paper 2 (Theory)", "Paper 3 (Practical)"],
    "Physics":               ["Paper 1 (Theory)", "Paper 2 (Theory)", "Paper 3 (Practical)"],
    "History & Government":  ["Paper 1 (Kenya History)", "Paper 2 (Africa & World History)"],
    "Geography":             ["Paper 1 (Physical Geography)", "Paper 2 (Human Geography)"],
    "CRE":                   ["Paper 1 (Old Testament)", "Paper 2 (New Testament)"],
    "Business Studies":      ["Paper 1 (Commerce)", "Paper 2 (Accounting)"],
    "Agriculture":           ["Paper 1 (Theory)", "Paper 2 (Theory)", "Paper 3 (Practical)"],
    "Computer Studies":      ["Paper 1 (Theory)", "Paper 2 (Practical)"],
}

TAGLINES = {
    "Mathematics": "Paper 1 & 2 — algebra, geometry, statistics and more.",
    "English": "Paper 1, 2 & 3 — comprehension, grammar, essay and oral.",
    "Kiswahili": "Karatasi 1, 2 & 3 — ufahamu, lugha, insha na fasihi.",
    "Biology": "Paper 1, 2 & 3 — theory and practicals.",
    "Chemistry": "Paper 1, 2 & 3 — theory and practicals.",
    "Physics": "Paper 1, 2 & 3 — theory and practicals.",
    "History & Government": "Paper 1 & 2 — Kenya, Africa and world history.",
    "Geography": "Paper 1 & 2 — physical and human geography.",
    "CRE": "Paper 1 & 2 — Old and New Testament.",
    "Business Studies": "Paper 1 & 2 — commerce and accounting.",
    "Agriculture": "Paper 1, 2 & 3 — theory and practicals.",
    "Computer Studies": "Paper 1 & 2 — theory and practicals.",
}

ALL_SUBJECTS_COMBO_KES = 3500   # all subjects past + 2026 prediction bundle

# ---------- Helpers ----------
def go(page):
    ss.page = page
    st.rerun()

def signed_in():
    return bool(ss.token and ss.me)

def api(method, path, payload=None):
    body = dict(payload or {})
    if ss.token:
        body["token"] = ss.token
    try:
        r = requests.request(
            method, f"{PAYMENT_URL}{path}",
            json=body if method == "POST" else None,
            headers={"X-App-Token": APP_TOKEN}, timeout=90,
        )
        data = r.json() if r.content else {}
        return r.status_code, data
    except Exception:
        return 0, {"error": "Could not reach the service. Try again."}

def owned(item_key):
    if not signed_in():
        return False
    owned_list = (ss.me or {}).get("owned", [])
    return item_key in owned_list

def fmt_kes(v):
    return f"KES {v:,}"

# ---------- Payment box ----------
def payment_box(name, kes):
    if not PAYMENT_URL:
        st.info("Payments are not connected yet.")
        return
    if not signed_in():
        st.warning("Sign in first, then pay.")
        if st.button("Sign in / Register", key=f"si_{name}", type="primary"):
            ss.return_to = ss.page
            go("account")
        return
    st.markdown(f"**Price: {fmt_kes(kes)}**")
    phone = st.text_input("M-Pesa phone number", placeholder="0712345678", key=f"phone_{name}")
    if st.button(f"Pay {fmt_kes(kes)} with M-Pesa", key=f"pay_{name}", type="primary", use_container_width=True):
        if not phone.strip():
            st.warning("Enter your M-Pesa phone number.")
        else:
            with st.spinner("Sending payment request…"):
                code, d = api("POST", "/pay/initiate", {"item": name, "kes": kes, "phone": phone.strip()})
            if code == 200:
                st.success("✅ Check your phone and enter your M-Pesa PIN.")
                ss[f"pending_{name}"] = True
                st.rerun()
            else:
                st.error(d.get("error", "Payment failed. Try again."))
    if ss.get(f"pending_{name}"):
        st.info("After paying, click below to confirm.")
        col1, col2 = st.columns(2)
        rp = col1.text_input("Phone you paid with", key=f"rp_{name}")
        rr = col2.text_input("M-Pesa code (from SMS)", key=f"rr_{name}")
        if st.button("Confirm payment", key=f"conf_{name}", type="primary", use_container_width=True):
            with st.spinner("Verifying…"):
                code, d = api("POST", "/pay/verify", {"item": name, "phone": rp, "ref": rr})
            if code == 200:
                st.success("🎉 Payment confirmed! Scroll down to download your papers.")
                ss[f"pending_{name}"] = False
                ss.me = d.get("user", ss.me)
                st.rerun()
            else:
                st.error(d.get("error", "Could not verify. Contact support."))

# ---------- Nav bar ----------
def nav_bar():
    st.markdown(
        "<style>"
        ".sa-nav button{font-size:20px!important;padding:6px!important;"
        "border-radius:10px!important;border:1.5px solid #1E40AF!important;"
        "background:#fff!important;color:#1E40AF!important;}"
        "</style>", unsafe_allow_html=True,
    )
    c1, c2, c3, c4 = st.columns(4)
    if c1.button("🏠", key="nav_h", use_container_width=True, help="Home"):
        go("home")
    if c2.button("📚", key="nav_p", use_container_width=True, help="Papers"):
        go("papers")
    if c3.button("🛒", key="nav_b", use_container_width=True, help="My downloads"):
        go("library")
    if c4.button("👤", key="nav_a", use_container_width=True, help="Account"):
        go("account")
    st.divider()

# ---------- Home page ----------
def home_page():
    nav_bar()
    st.markdown(
        "<div style='text-align:center;padding:16px 0 8px'>"
        "<h1 style='font-size:28px;margin:0'>📚 KCSE Revision Hub</h1>"
        "<p style='color:#555;margin:4px 0 0'>Past papers & 2026 prediction papers — all subjects</p>"
        "</div>", unsafe_allow_html=True,
    )

    # Banner
    st.markdown(
        "<div style='background:linear-gradient(135deg,#1E3A8A,#2563EB);border-radius:16px;"
        "padding:20px;color:#fff;text-align:center;margin:12px 0'>"
        "<h2 style='margin:0;font-size:22px'>🔥 2026 KCSE Prediction Papers</h2>"
        "<p style='margin:6px 0 0;opacity:0.9'>Based on trend analysis of 2015–2024 past papers</p>"
        "<p style='margin:4px 0 0;font-size:13px;opacity:0.8'>All 12 subjects available</p>"
        "</div>", unsafe_allow_html=True,
    )

    # Quick subject grid
    st.markdown("### Pick a subject")
    cols = st.columns(3)
    for i, subj in enumerate(SUBJECTS):
        with cols[i % 3].container(border=True):
            st.markdown(f"**{EMOJI[subj]} {subj}**")
            paper_count = len(PAPERS.get(subj, []))
            st.caption(f"{paper_count} papers · from {fmt_kes(PRICES['past'])}")
            if st.button("View papers", key=f"home_subj_{subj}", use_container_width=True):
                ss.subject = subj
                go("subject")

    # All subjects bundle
    st.divider()
    with st.container(border=True):
        st.markdown("### 🎁 Full Bundle — All 12 Subjects")
        st.markdown(f"Past papers (2015–2024) **+** 2026 prediction papers for every subject.")
        st.markdown(f"**{fmt_kes(ALL_SUBJECTS_COMBO_KES)}** — save over KES 2,000")
        if st.button("Buy full bundle", key="buy_bundle", type="primary", use_container_width=True):
            ss.subject = None
            go("bundle")

# ---------- Papers listing ----------
def papers_page():
    nav_bar()
    st.markdown("## 📚 All Subjects")
    for subj in SUBJECTS:
        with st.expander(f"{EMOJI[subj]} {subj}"):
            st.caption(TAGLINES[subj])
            c1, c2, c3 = st.columns(3)
            if c1.button(f"Past Papers\n{fmt_kes(PRICES['past'])}", key=f"pp_{subj}", use_container_width=True):
                ss.subject = subj; ss.paper_type = "past"; go("buy")
            if c2.button(f"2026 Prediction\n{fmt_kes(PRICES['prediction'])}", key=f"pred_{subj}", use_container_width=True):
                ss.subject = subj; ss.paper_type = "prediction"; go("buy")
            if c3.button(f"Both\n{fmt_kes(PRICES['combo'])}", key=f"combo_{subj}", use_container_width=True):
                ss.subject = subj; ss.paper_type = "combo"; go("buy")

# ---------- Subject page ----------
def subject_page():
    nav_bar()
    subj = ss.get("subject", "")
    if not subj:
        go("papers"); return
    st.markdown(f"## {EMOJI.get(subj,'📄')} {subj}")
    st.caption(TAGLINES.get(subj, ""))

    # Show papers included
    papers = PAPERS.get(subj, [])
    if papers:
        st.markdown("**Papers included:**")
        for p in papers:
            st.markdown(f"- {p}")
    st.markdown("---")

    for ptype, label in PAPER_TYPES.items():
        kes = PRICES[ptype]
        item_key = f"{subj}::{ptype}"
        with st.container(border=True):
            col_l, col_r = st.columns([3, 1])
            col_l.markdown(f"**{label}**")
            col_l.caption(fmt_kes(kes))
            if owned(item_key):
                if col_r.button("⬇️ Download", key=f"dl_{item_key}", use_container_width=True, type="primary"):
                    ss.dl_item = item_key; go("download")
            else:
                if col_r.button("Buy", key=f"buy_{item_key}", use_container_width=True):
                    ss.subject = subj; ss.paper_type = ptype; go("buy")

# ---------- Buy page ----------
def buy_page():
    nav_bar()
    subj = ss.get("subject", "")
    ptype = ss.get("paper_type", "past")
    if not subj:
        go("papers"); return
    label = PAPER_TYPES[ptype]
    kes = PRICES[ptype]
    item_key = f"{subj}::{ptype}"
    st.markdown(f"## 🛒 {EMOJI.get(subj,'📄')} {subj}")
    st.markdown(f"**{label}**")
    if owned(item_key):
        st.success("You already own this paper. Go to My Downloads.")
        if st.button("⬇️ My Downloads", type="primary"):
            go("library")
        return
    payment_box(item_key, kes)

# ---------- Bundle page ----------
def bundle_page():
    nav_bar()
    st.markdown("## 🎁 Full Bundle — All 12 Subjects")
    st.markdown(
        "Get **past papers (2015–2024)** and **2026 prediction papers** for all 12 KCSE subjects.\n\n"
        f"**{fmt_kes(ALL_SUBJECTS_COMBO_KES)}** (save over KES 2,000 vs buying individually)"
    )
    if owned("BUNDLE::all"):
        st.success("You own the full bundle! Go to My Downloads.")
        if st.button("⬇️ My Downloads", type="primary"):
            go("library")
        return
    payment_box("BUNDLE::all", ALL_SUBJECTS_COMBO_KES)

# ---------- Library (downloads) ----------
def library_page():
    nav_bar()
    st.markdown("## ⬇️ My Downloads")
    if not PAYMENT_URL:
        st.info("Accounts not connected yet.")
        return
    if not signed_in():
        st.info("Sign in to see your purchased papers.")
        if st.button("Sign in", type="primary"):
            go("account")
        return
    owned_items = (ss.me or {}).get("owned", [])
    if not owned_items:
        st.info("You haven't purchased any papers yet.")
        if st.button("Browse papers", type="primary"):
            go("papers")
        return
    for item in owned_items:
        parts = item.split("::")
        if len(parts) == 2:
            subj, ptype = parts
            label = PAPER_TYPES.get(ptype, ptype)
            with st.container(border=True):
                col_l, col_r = st.columns([3, 1])
                col_l.markdown(f"**{EMOJI.get(subj,'📄')} {subj}**")
                col_l.caption(label)
                # Download link fetched from backend
                if col_r.button("⬇️ Download", key=f"dl_{item}", use_container_width=True, type="primary"):
                    with st.spinner("Getting download link…"):
                        code, d = api("POST", "/store/download", {"item": item})
                    if code == 200:
                        link = d.get("url", "")
                        if link:
                            st.markdown(f"[Click here to download]({link})")
                        else:
                            st.error("No download link found. Contact support.")
                    else:
                        st.error(d.get("error", "Could not get download link."))

# ---------- Account page ----------
def account_page():
    nav_bar()
    st.markdown("## 👤 Account")
    if not PAYMENT_URL:
        st.info("Accounts are not connected yet.")
        return
    if signed_in():
        st.success(f"Signed in as **{ss.me.get('name','')}** ({ss.me.get('email','')})")
        if st.button("Sign out", key="signout"):
            ss.token = None; ss.me = None; go("home")
        return
    t1, t2 = st.tabs(["Sign in", "Register"])
    with t1:
        em = st.text_input("Email", key="si_em")
        pw = st.text_input("Password", type="password", key="si_pw")
        if st.button("Sign in", key="si_btn", type="primary", use_container_width=True):
            with st.spinner("Signing in…"):
                code, d = api("POST", "/auth/login", {"email": em, "password": pw})
            if code == 200 and d.get("user"):
                ss.token = d["user"].get("token") or d.get("token", "")
                ss.me = d["user"]; go(ss.get("return_to") or "home")
            else:
                st.error(d.get("error", "Sign in failed."))
    with t2:
        nm = st.text_input("Your name", key="su_nm")
        em2 = st.text_input("Email", key="su_em")
        pw2 = st.text_input("Password (at least 8 characters)", type="password", key="su_pw")
        pw3 = st.text_input("Repeat password", type="password", key="su_pw2")
        if st.button("Create account", key="su_btn", type="primary", use_container_width=True):
            if pw2 != pw3:
                st.error("Passwords do not match.")
            elif len(pw2) < 8:
                st.error("Password must be at least 8 characters.")
            else:
                with st.spinner("Creating account…"):
                    code, d = api("POST", "/auth/register", {"name": nm, "email": em2, "password": pw2})
                if code == 200 and d.get("user"):
                    ss.token = d["user"].get("token") or d.get("token", "")
                    ss.me = d["user"]; go("home")
                else:
                    st.error(d.get("error", "Registration failed."))

# ---------- Router ----------
page = ss.page
if page == "home":
    home_page()
elif page == "papers":
    papers_page()
elif page == "subject":
    subject_page()
elif page == "buy":
    buy_page()
elif page == "bundle":
    bundle_page()
elif page == "library":
    library_page()
elif page == "account":
    account_page()
else:
    home_page()
