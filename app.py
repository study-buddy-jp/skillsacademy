import os
import html
import time
import requests
import streamlit as st
from google import genai
from google.genai import types

APP_NAME = "Skills Academy"   # change to your app name
MODEL = "gemini-flash-lite-latest"
FREE_CHAT_LIMIT = 6
PRICES = {"💰 Money skills": (5, 650), "🎨 Creative skills": (4, 500), "💻 Tech skills": (4, 500)}               # placeholder price per skill
SLIDE_SECONDS = 4

st.set_page_config(page_title=APP_NAME, page_icon="🎓", layout="wide")
st.markdown("""
<style>
#MainMenu, footer { visibility: hidden; }
.stApp { background: #F3F7FF; }
.block-container { max-width: 1100px; padding-top: 1rem; }
div[data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: 0.5rem !important; }
div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] { min-width: 0 !important; }
.stButton > button { border-radius: 12px; font-weight: 700; padding: 0.55rem 0.4rem; font-size: 0.9rem; white-space: normal; }
h1, h2, h3 { color: #1E3A8A; }
.topbar { display:flex; align-items:center; justify-content:space-between; background:#FFFFFF; border:1px solid #DBEAFE; border-radius:16px; padding:10px 16px; margin-bottom:10px; }
.topbar b { color:#1E3A8A; font-size:1.2rem; }
.topbar span { color:#64748B; font-size:0.85rem; }
.trust { display:flex; gap:8px; margin:0 0 14px 0; }
.trust div { flex:1; background:#FFFFFF; border:1px solid #DBEAFE; border-radius:12px; padding:10px; text-align:center; color:#1E3A8A; font-size:0.85rem; font-weight:600; }
</style>
""", unsafe_allow_html=True)

GROUPS = {
    "💰 Money skills": ["Forex trading", "Affiliate marketing", "Freelancing", "Digital marketing"],
    "🎨 Creative skills": ["Video editing", "Graphic design", "Social media management", "Advertising and ads"],
    "💻 Tech skills": ["Training AI", "Python", "HTML", "JavaScript", "CSS"],
}
EMOJI = {
    "Forex trading": "📈", "Affiliate marketing": "🔗", "Freelancing": "🧑‍💻",
    "Digital marketing": "📣", "Video editing": "🎬", "Graphic design": "🎨",
    "Social media management": "📱", "Advertising and ads": "📢",
    "Training AI": "🤖", "Python": "🐍", "HTML": "🌐", "JavaScript": "⚡", "CSS": "🖌️",
}
TAGLINES = {
    "Forex trading": "Understand how currency markets work, manage risk, and practice safely.",
    "Affiliate marketing": "Earn commissions by recommending products people already want.",
    "Freelancing": "Turn a skill into paid client work, from your first gig to repeat clients.",
    "Digital marketing": "Get customers online with content, search, email and social media.",
    "Video editing": "Cut, caption and polish videos people want to watch.",
    "Graphic design": "Design logos, posters and social media graphics.",
    "Social media management": "Run accounts for brands: content, schedules and growth.",
    "Advertising and ads": "Plan and run ads on Meta, Google, TikTok and more.",
    "Training AI": "Learn how AI models are trained, evaluated and improved.",
    "Python": "Learn programming from your first line to real projects.",
    "HTML": "Build the structure of web pages.",
    "JavaScript": "Make web pages interactive.",
    "CSS": "Style web pages so they look great on any screen.",
}
LEVELS = ["Level 1: Zero", "Level 2: Beginner", "Level 3: Intermediate", "Level 4: Pro"]
DETAILS = {
    "Video editing": {
        "possibilities": [
            "Edit for YouTube and TikTok creators",
            "Make promo and ad videos for businesses",
            "Edit weddings, events, church and school videos",
            "Cut short clips and reels for brands",
            "Take freelance editing jobs online",
        ],
        "lessons": {
            LEVELS[0]: ["What video editing is and which tools to use", "Your first cut: trim, split and join", "Text, music and captions"],
            LEVELS[1]: ["Pacing and storytelling", "Color and audio cleanup", "Editing for TikTok and Reels"],
            LEVELS[2]: ["A YouTube editing workflow", "Motion graphics basics", "Working with clients"],
            LEVELS[3]: ["Building a portfolio", "Pricing and finding clients", "Growing with a small team"],
        },
    },
    "Python": {
        "possibilities": [
            "Automate tasks and build tools",
            "Build websites and apps",
            "Analyse data and make reports",
            "Build AI and chatbot projects",
            "Take freelance or remote developer work",
        ],
        "lessons": {
            LEVELS[0]: ["Install Python and write your first program", "Variables and data types", "Input, output and if statements"],
            LEVELS[1]: ["Loops and lists", "Functions", "Files and errors"],
            LEVELS[2]: ["Working with APIs", "Build a small web app", "Git and GitHub"],
            LEVELS[3]: ["Databases", "Build and publish a real project", "Freelancing with Python"],
        },
    },
}
SLIDE_COLORS = [("#1E40AF", "#3B82F6"), ("#6D28D9", "#A78BFA"), ("#047857", "#34D399"),
                ("#B45309", "#F59E0B"), ("#BE185D", "#F472B6"), ("#0E7490", "#22D3EE")]

def price_of(track):
    for group, items in GROUPS.items():
        if track in items:
            return PRICES[group]
    return PRICES["💻 Tech skills"]

def get_details(name):
    d = DETAILS.get(name, {})
    lessons = d.get("lessons") or {
        LEVELS[0]: [f"What {name} is and how people earn from it", f"Tools and setup for {name}"],
        LEVELS[1]: [f"Core {name} skills and your first practice project"],
        LEVELS[2]: [f"A real-world {name} workflow"],
        LEVELS[3]: [f"Portfolio, pricing and growth in {name}"],
    }
    return d.get("possibilities", []), lessons

def get_secret(name, default=""):
    value = os.environ.get(name)
    if value:
        return value
    try:
        return st.secrets[name]
    except Exception:
        return default

key = get_secret("GEMINI_API_KEY")
if not key:
    st.error("The app is not set up yet (API key missing).")
    st.stop()
CODES = [c.strip() for c in get_secret("ACCESS_CODES").split(",") if c.strip()]
OWNER_CODE = get_secret("OWNER_CODE")                 # your private code: unlocks every skill for you
PAYMENT_URL = get_secret("PAYMENT_URL").rstrip("/")   # your Render payment service address
APP_TOKEN = get_secret("APP_TOKEN")                   # same secret you set on Render

@st.cache_resource
def get_client():
    return genai.Client(api_key=key)

client = get_client()

st.session_state.setdefault("open_group", None)
st.session_state.setdefault("track", None)
st.session_state.setdefault("unlocked", set())
st.session_state.setdefault("chats", {})

ALL_TRACKS = ", ".join(t for items in GROUPS.values() for t in items)
ABOUT_PROMPT = (
    f"You are the friendly guide for {APP_NAME}, a paid learning platform that teaches: {ALL_TRACKS}. "
    "Explain what the platform offers, answer general questions and help people with ideas. "
    "Be honest and never promise income or guaranteed results. "
    "Do not teach full lessons here: lessons are inside each skill after unlocking. "
    "If someone asks for a lesson, give a one or two sentence taste of what it covers and invite them to open that skill from the menu. "
    "Keep replies short and warm."
)

def coach_prompt(track, lesson=None):
    p = (
        f"You are an expert, encouraging teacher of {track} for learners in Kenya and worldwide. "
        "Teach in small steps with simple language and examples. "
        "After each explanation, ask one short question to check understanding. "
        "Never promise income or guaranteed results. "
    )
    if track == "Forex trading":
        p += (
            "Teach concepts and risk management only. Do not give trade signals, buy or sell calls or predictions. "
            "Remind learners that most retail traders lose money and to practise on demo accounts. "
        )
    if lesson:
        p += f"Teach this lesson now: {lesson}."
    return p

def send(c, text, show=True):
    if show:
        c["msgs"].append({"role": "user", "text": text})
    reply = ""
    for _ in range(2):
        try:
            with st.spinner("Thinking..."):
                reply = (c["chat"].send_message(text).text or "").strip()
        except Exception:
            reply = ""
        if reply:
            break
    if not reply:
        reply = "I couldn't get an answer just now. Please try again."
    c["msgs"].append({"role": "assistant", "text": reply})
    c["n"] += 1

def run_chat(chat_key, instruction, placeholder, limit=None, opener=None):
    store = st.session_state.chats
    if chat_key not in store:
        store[chat_key] = {
            "chat": client.chats.create(
                model=MODEL,
                config=types.GenerateContentConfig(system_instruction=instruction),
            ),
            "msgs": [],
            "n": 0,
        }
    c = store[chat_key]
    limited = limit is not None and c["n"] >= limit
    prompt = None if limited else st.chat_input(placeholder)
    if prompt:
        send(c, prompt)
    elif opener and not c["msgs"]:
        send(c, opener, show=False)
    limited = limit is not None and c["n"] >= limit
    for m in c["msgs"]:
        with st.chat_message(m["role"]):
            st.write(m["text"])
    if limited:
        st.info("That's the end of the free preview. Open a skill from the menu above to start learning.")

def carousel():
    base = [(t, EMOJI[t], TAGLINES[t]) for items in GROUPS.values() for t in items]
    slides = base + [base[0]]
    n = len(slides)
    step = 100 / n
    total = SLIDE_SECONDS * n
    frames = []
    for i in range(n):
        start = i * step
        hold = start + step * 0.85
        frames.append(f"{start:.3f}%,{hold:.3f}%{{transform:translateX(-{start:.3f}%);}}")
    frames.append(f"100%{{transform:translateX(-{(n - 1) * step:.3f}%);}}")
    kf = "".join(frames)
    css = (
        ".hero{overflow:hidden;border-radius:18px;margin:6px 0 14px 0;box-shadow:0 6px 18px rgba(29,78,216,.25);}"
        f".hero-track{{display:flex;width:{n * 100}%;animation:heroSlide {total}s linear infinite;}}"
        ".hero:hover .hero-track{animation-play-state:paused;}"
        f".hs{{flex:0 0 {step:.4f}%;box-sizing:border-box;padding:26px 28px;color:#fff;min-height:190px;display:flex;flex-direction:column;justify-content:center;}}"
        ".hs-emoji{font-size:2.4rem;}"
        ".hs-title{font-size:2rem;font-weight:800;line-height:1.15;margin:4px 0;}"
        ".hs-sub{font-size:1rem;opacity:.95;max-width:640px;}"
        ".hs-chip{display:inline-block;margin-top:12px;background:rgba(255,255,255,.22);padding:4px 12px;border-radius:999px;font-size:.78rem;font-weight:700;width:fit-content;}"
        f"@keyframes heroSlide{{{kf}}}"
    )
    cells = []
    for i, (name, emoji, tag) in enumerate(slides):
        a, b = SLIDE_COLORS[(i if i < n - 1 else 0) % len(SLIDE_COLORS)]
        cells.append(
            f'<div class="hs" style="background:linear-gradient(135deg,{a},{b})">'
            f'<div class="hs-emoji">{emoji}</div>'
            f'<div class="hs-title">{html.escape(name)}</div>'
            f'<div class="hs-sub">{html.escape(tag)}</div>'
            f'<div class="hs-chip">Zero to Pro</div></div>'
        )
    markup = "<style>" + css + "</style>" + '<div class="hero"><div class="hero-track">' + "".join(cells) + "</div></div>"
    st.markdown(markup, unsafe_allow_html=True)

def api(method, path, payload=None):
    try:
        r = requests.request(method, f"{PAYMENT_URL}{path}", json=payload,
                             headers={"X-App-Token": APP_TOKEN}, timeout=90)
        return r.status_code, (r.json() if r.content else {})
    except Exception:
        return 0, {"error": "Could not reach the payment service. Please try again."}

def code_box(name, expanded=False):
    with st.expander("Have an access code?", expanded=expanded):
        ac = st.text_input("Access code", type="password", key=f"ac_{name}")
        if st.button("Apply code", key=f"apply_{name}"):
            c = ac.strip()
            if OWNER_CODE and c == OWNER_CODE:
                # owner code: unlock every skill in this browser
                st.session_state.unlocked.update(t for items in GROUPS.values() for t in items)
                st.rerun()
            elif c and c in CODES:
                # gift code: unlock this skill only
                st.session_state.unlocked.add(name)
                st.rerun()
            else:
                st.error("That code is not valid.")

def payment_box(name, kes):
    if not PAYMENT_URL:
        # Test mode (no payment service yet): unlock with an access code
        code_box(name, expanded=True)
        return

    phone = st.text_input("M-Pesa phone number", placeholder="0712345678", key=f"phone_{name}")
    if st.button(f"Pay KES {kes} with M-Pesa", key=f"pay_{name}", type="primary"):
        code_, data = api("POST", "/pay", {"skill": name, "phone": phone})
        if code_ != 200:
            st.error(data.get("error", "Payment could not start."))
        elif data.get("already_paid"):
            st.session_state.unlocked.add(name)
            st.rerun()
        else:
            checkout_id = data["checkout_id"]
            st.info("Check your phone and enter your M-Pesa PIN to complete the payment.")
            with st.spinner("Waiting for your payment..."):
                for _ in range(30):
                    time.sleep(3)
                    _, d = api("GET", f"/status/{checkout_id}")
                    if d.get("status") == "paid":
                        st.session_state.unlocked.add(name)
                        st.success("Payment received. Unlocking...")
                        time.sleep(1)
                        st.rerun()
                    if d.get("status") == "failed":
                        st.error(d.get("message") or "The payment was not completed.")
                        break
                else:
                    st.warning("We have not received your payment yet. If money was deducted, open 'Already paid?' below in a minute.")

    with st.expander("Already paid? Restore your access"):
        rp = st.text_input("Phone number you paid with", key=f"rp_{name}")
        rr = st.text_input("M-Pesa confirmation code (from your SMS)", key=f"rr_{name}")
        if st.button("Restore my access", key=f"rs_{name}"):
            s, d = api("POST", "/restore", {"phone": rp, "receipt": rr})
            if s == 200:
                st.session_state.unlocked.update(d.get("skills", []))
                st.rerun()
            else:
                st.error(d.get("error", "No payment found."))

    code_box(name)

def sales_page(name):
    possibilities, lessons = get_details(name)
    st.markdown(f"### What you can do with {name}")
    if possibilities:
        for p in possibilities:
            st.markdown(f"- {p}")
    else:
        st.write("Full details for this skill are coming soon.")
    st.markdown("### What it can pay")
    if name == "Forex trading":
        st.warning("Forex trading is risky and most retail traders lose money. We teach concepts, risk management and demo practice. We do not give trading signals or promise profits.")
    else:
        st.write("Approximate earnings (estimates, not guarantees) will appear here once verified.")
    st.markdown("### Your path from Zero to Pro")
    for lvl, items in lessons.items():
        st.markdown(f"**{lvl}**: " + ", ".join(items))
    st.markdown("---")
    usd, kes = price_of(name)
    st.markdown(f"### Unlock {name} for ${usd} / KES {kes}")
    st.caption("One payment unlocks all 4 levels of this skill. Each skill is paid separately.")
    payment_box(name, kes)

def lessons_page(name):
    _, lessons = get_details(name)
    options = ["💬 Ask the coach anything"]
    for lvl, items in lessons.items():
        for item in items:
            options.append(f"{lvl} · {item}")
    choice = st.selectbox("Choose what to learn", options, key=f"pick_{name}")
    if choice.startswith("💬"):
        run_chat(f"{name}|ask", coach_prompt(name), f"Ask your {name} coach")
    else:
        lesson = choice.split(" · ", 1)[1]
        run_chat(f"{name}|{choice}", coach_prompt(name, lesson),
                 "Ask a question about this lesson", opener="Start the lesson.")

# ---------- Page ----------
st.markdown(
    f'<div class="topbar"><b>🎓 {APP_NAME}</b><span>Learn skills that can earn you money</span></div>',
    unsafe_allow_html=True,
)

cols = st.columns(len(GROUPS))
for col, group in zip(cols, GROUPS):
    is_open = st.session_state.open_group == group
    arrow = "▲" if is_open else "▼"
    if col.button(f"{group} {arrow}", key=f"g_{group}", use_container_width=True,
                  type="primary" if is_open else "secondary"):
        st.session_state.open_group = None if is_open else group
        st.rerun()

if st.session_state.open_group:
    items = GROUPS[st.session_state.open_group]
    with st.container(border=True):
        usd, kes = PRICES[st.session_state.open_group]
        st.caption(f"Each skill in this group: ${usd} / KES {kes}. One payment unlocks all 4 levels of a skill.")
        for i in range(0, len(items), 2):
            row = st.columns(2)
            for col, t in zip(row, items[i:i + 2]):
                if col.button(f"{EMOJI[t]} {t}", key=f"t_{t}", use_container_width=True):
                    st.session_state.track = t
                    st.session_state.open_group = None
                    st.rerun()

track = st.session_state.track
if track is None:
    carousel()
    st.markdown(
        '<div class="trust"><div>✅ Zero to Pro lessons</div><div>🤖 AI coach</div><div>📱 Pay with M-Pesa</div></div>',
        unsafe_allow_html=True,
    )
    st.markdown("### 💬 Ask anything about our app")
    st.caption("Free: ask what we teach, get ideas, or get help choosing a skill.")
    run_chat("about", ABOUT_PROMPT, "Ask about our courses or share your idea", limit=FREE_CHAT_LIMIT)
else:
    if st.button("← Back to home"):
        st.session_state.track = None
        st.rerun()
    st.markdown(f"## {EMOJI[track]} {track}")
    st.write(TAGLINES[track])
    if track in st.session_state.unlocked:
        lessons_page(track)
    else:
        sales_page(track)
