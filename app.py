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

# ---------- Menu and prices ----------
GROUPS = {
    "💰 Money skills": ["Forex trading", "Affiliate marketing", "Freelancing", "Digital marketing", "Data entry"],
    "✍️ Freelance writing": ["Writing for freelancing", "Transcribing", "Copywriting"],
    "🎨 Creative skills": ["Video editing", "Graphic design", "Social media management", "Advertising and ads"],
    "💻 Tech skills": ["Training AI", "Python", "HTML", "JavaScript", "CSS", "Web development",
                       "App development", "Coding basics", "Cyber security", "Ethical hacking"],
    "⚡ Quick tips": ["Content creation tips"],
}
# (US dollars, Kenya shillings) for each skill in the group
PRICES = {
    "💰 Money skills": (5, 650),
    "✍️ Freelance writing": (4, 500),
    "🎨 Creative skills": (4, 500),
    "💻 Tech skills": (4, 500),
    "⚡ Quick tips": (2.30, 300),
}
QUICK = set(GROUPS["⚡ Quick tips"])

EMOJI = {
    "Forex trading": "📈", "Affiliate marketing": "🔗", "Freelancing": "🧑‍💻",
    "Digital marketing": "📣", "Data entry": "⌨️",
    "Writing for freelancing": "✍️", "Transcribing": "🎧", "Copywriting": "📝",
    "Video editing": "🎬", "Graphic design": "🎨",
    "Social media management": "📱", "Advertising and ads": "📢",
    "Training AI": "🤖", "Python": "🐍", "HTML": "🌐", "JavaScript": "⚡", "CSS": "🖌️",
    "Web development": "💻", "App development": "📲", "Coding basics": "🧩",
    "Cyber security": "🛡️", "Ethical hacking": "🕵️",
    "Content creation tips": "💡",
}
TAGLINES = {
    "Forex trading": "Understand how currency markets work, manage risk, and practice safely.",
    "Affiliate marketing": "Earn commissions by recommending products people already want.",
    "Freelancing": "Turn a skill into paid client work, from your first gig to repeat clients.",
    "Digital marketing": "Get customers online with content, search, email and social media.",
    "Data entry": "Enter, clean and organise data accurately for clients.",
    "Writing for freelancing": "Write articles and web content that clients pay for.",
    "Transcribing": "Turn audio and video into accurate text.",
    "Copywriting": "Write words that persuade people to act.",
    "Video editing": "Cut, caption and polish videos people want to watch.",
    "Graphic design": "Design logos, posters and social media graphics.",
    "Social media management": "Run accounts for brands: content, schedules and growth.",
    "Advertising and ads": "Plan and run ads on Meta, Google, TikTok and more.",
    "Training AI": "Learn how AI models are trained, evaluated and improved.",
    "Python": "Learn programming from your first line to real projects.",
    "HTML": "Build the structure of web pages.",
    "JavaScript": "Make web pages interactive.",
    "CSS": "Style web pages so they look great on any screen.",
    "Web development": "Build websites and web apps from scratch.",
    "App development": "Plan, build and publish mobile apps.",
    "Coding basics": "Start coding from zero, no experience needed.",
    "Cyber security": "Protect people and businesses from online threats.",
    "Ethical hacking": "Learn legal, permission-based security testing.",
    "Content creation tips": "Quick, practical tips for better videos and posts.",
}

LEVELS = ["Level 1: Zero", "Level 2: Beginner", "Level 3: Intermediate", "Level 4: Pro"]

def _d(poss, l1, l2, l3, l4):
    return {"possibilities": poss, "lessons": dict(zip(LEVELS, [l1, l2, l3, l4]))}

DETAILS = {
    "Forex trading": _d(
        ["Understand how currency markets work and why prices move",
         "Learn to read charts and basic price patterns",
         "Practise risk management and position sizing on a demo account",
         "Build a trading journal and a rules-based plan",
         "Explore careers around markets: analysis, education, fintech support"],
        ["What forex is: pairs, pips and lots", "How brokers work and how to spot scams", "Opening and using a demo account"],
        ["Reading candlestick charts", "Support, resistance and trends", "Risk per trade and stop losses"],
        ["Building a written trading plan", "Economic news and market sessions", "Journaling and reviewing your trades"],
        ["Trading psychology and discipline", "Backtesting a strategy on a demo account", "Protecting your capital and knowing when to stop"]),
    "Affiliate marketing": _d(
        ["Recommend products and earn a commission per sale or lead",
         "Build a niche audience on TikTok, YouTube, Instagram or a blog",
         "Write honest reviews and comparison content",
         "Promote local and international affiliate programs",
         "Run a WhatsApp or email list that recommends products"],
        ["What affiliate marketing is and how commissions work", "Finding legitimate programs and avoiding scams", "Picking a niche you can stick with"],
        ["Creating your first affiliate content", "Tracking links and understanding your numbers", "Disclosure rules and building trust"],
        ["Growing an audience with consistent content", "Email and WhatsApp list building", "Writing reviews that convert"],
        ["Scaling with several programs and channels", "Testing and improving what works", "Turning your results into a repeatable system"]),
    "Freelancing": _d(
        ["Sell skills like writing, design, video and coding to clients online",
         "Work on platforms such as Upwork, Fiverr and Freelancer",
         "Find local clients through WhatsApp and social media",
         "Build a long-term client base and monthly retainers",
         "Combine freelancing with a job or studies"],
        ["What freelancing is and which skill to start with", "Setting up your profile on a freelance platform", "Spotting and avoiding client scams"],
        ["Writing proposals that get replies", "Pricing your work and setting terms", "Delivering your first job well"],
        ["Getting reviews and repeat clients", "Time management with several clients", "Receiving payments from abroad in Kenya"],
        ["Raising your rates", "Building a personal brand and portfolio site", "Growing from solo freelancer to small team"]),
    "Digital marketing": _d(
        ["Run marketing for local businesses",
         "Manage social media, ads and email campaigns",
         "Work in an agency or an in-house marketing team",
         "Build and market your own products",
         "Offer SEO and content services"],
        ["How digital marketing works: channels and goals", "Understanding customers and offers", "Setting up business pages and accounts"],
        ["Content marketing basics", "Search engine optimization basics", "Email and WhatsApp marketing"],
        ["Running paid ads on a small budget", "Analytics: reading what works", "Funnels and landing pages"],
        ["Planning a full campaign", "Reporting to clients", "Pricing and selling marketing services"]),
    "Data entry": _d(
        ["Enter, clean and organise data for businesses and organisations",
         "Take remote data entry and data cleaning jobs",
         "Fill spreadsheets and forms from documents",
         "Support research and surveys with data collection",
         "Grow into data analysis and bookkeeping support"],
        ["What data entry work is and where the jobs are", "Fast, accurate typing and keyboard shortcuts", "Spotting fake data entry job scams"],
        ["Excel and Google Sheets basics", "Cleaning messy data", "Working accurately from source documents"],
        ["Formulas, sorting and filtering", "Forms, databases and simple automation", "Quality checks and reducing errors"],
        ["Handling confidential data responsibly", "Building a portfolio and finding clients", "Moving up to data analysis"]),
    "Writing for freelancing": _d(
        ["Write blog posts, articles and web content for clients",
         "Write product descriptions, newsletters and social posts",
         "Ghostwrite for business owners and creators",
         "Edit and proofread other people's writing",
         "Build a steady stream of writing clients"],
        ["What freelance writers do and the types of writing jobs", "Writing clearly: structure and simple language", "Choosing a niche"],
        ["Researching and writing a full article", "Editing your own work", "Making a portfolio of writing samples"],
        ["Pitching clients and writing proposals", "SEO writing basics", "Meeting deadlines and handling revisions"],
        ["Pricing: per word, per article and retainers", "Building long-term clients", "Moving into specialised, higher-paid writing"]),
    "Transcribing": _d(
        ["Turn audio and video into accurate text",
         "Work for transcription companies and platforms",
         "Transcribe for podcasters, researchers, lawyers and churches",
         "Create captions and subtitles",
         "Use AI tools to work faster while checking accuracy"],
        ["What transcription is: types and formats", "Tools: headphones, software and shortcuts", "Typing speed and accuracy basics"],
        ["Verbatim and clean verbatim styles", "Timestamps and speaker labels", "Handling accents, noise and unclear audio"],
        ["Using AI transcripts and editing them correctly", "Captions and subtitles", "Quality checks and passing platform tests"],
        ["Finding steady clients", "Pricing per audio minute", "Specialising: legal, medical or academic transcription"]),
    "Copywriting": _d(
        ["Write ads, sales pages and product descriptions that persuade",
         "Write emails, scripts and social media captions for brands",
         "Work with businesses, agencies and creators",
         "Specialise in a niche such as tech, health or education",
         "Build a portfolio and charge for results-focused writing"],
        ["What copywriting is and how it differs from other writing", "Understanding the customer and the offer", "Headlines and hooks"],
        ["Writing benefits instead of features", "Frameworks like AIDA and PAS", "Writing a simple ad and landing page"],
        ["Email sequences", "Social media and video script copy", "Testing and improving copy"],
        ["Landing client work and retainers", "Pricing your copy projects", "Building authority in a niche"]),
    "Video editing": _d(
        ["Edit for YouTube and TikTok creators",
         "Make promo and ad videos for businesses",
         "Edit weddings, events, church and school videos",
         "Cut short clips and reels for brands",
         "Take freelance editing jobs online"],
        ["What video editing is and which tools to use", "Your first cut: trim, split and join", "Text, music and captions"],
        ["Pacing and storytelling", "Color and audio cleanup", "Editing for TikTok and Reels"],
        ["A YouTube editing workflow", "Motion graphics basics", "Working with clients"],
        ["Building a portfolio", "Pricing and finding clients", "Growing with a small team"]),
    "Graphic design": _d(
        ["Design logos, posters and social media graphics for businesses",
         "Create branding for small shops, churches and events",
         "Make thumbnails, flyers and ad creatives",
         "Sell templates and designs online",
         "Take freelance design work on platforms"],
        ["What graphic design is and the tools to use", "Layout, alignment and spacing basics", "Colours and fonts that work together"],
        ["Designing your first poster and social post", "Logo design basics", "Exporting files for print and web"],
        ["Building a brand identity kit", "Designing ads and thumbnails", "Working with client feedback"],
        ["Building a portfolio", "Pricing designs and finding clients", "Moving into branding and packaging work"]),
    "Social media management": _d(
        ["Run social accounts for small businesses and creators",
         "Plan content calendars and schedule posts",
         "Grow audiences and engage customers",
         "Report results to clients",
         "Work with agencies or start your own"],
        ["What social media managers do", "Choosing platforms for a business", "Setting up and optimising profiles"],
        ["Content calendars and content types", "Captions, simple graphics and reels", "Scheduling tools"],
        ["Engagement, comments and customer messages", "Analytics and monthly reports", "Handling bad reviews and crises"],
        ["Pricing packages and contracts", "Managing several clients", "Building an agency or specialising"]),
    "Advertising and ads": _d(
        ["Run ads on Meta, Google, TikTok and YouTube for businesses",
         "Create ad creatives and write ad copy",
         "Plan budgets and test audiences",
         "Work as a media buyer or ads specialist",
         "Help local businesses get customers through ads"],
        ["How online advertising works: reach, clicks and conversions", "Ad accounts, pixels and set-up", "Ad policies and what gets accounts banned"],
        ["Your first Meta campaign on a small budget", "Targeting audiences", "Creating ad images, videos and copy"],
        ["Google search ads basics", "Testing and optimising campaigns", "Reading ad reports"],
        ["Scaling budgets safely", "Reporting to clients and keeping them", "Pricing ad management services"]),
    "Training AI": _d(
        ["Evaluate and rate AI answers (AI training and data annotation work)",
         "Write prompts and test AI models for quality and safety",
         "Label and clean data used to train models",
         "Work as an AI trainer, annotator or reviewer on freelance platforms",
         "Grow toward prompt engineering and AI product roles"],
        ["What AI training is and how chatbots learn", "Types of AI training work: rating, labelling, prompt writing", "Spotting legitimate AI training platforms and avoiding scams"],
        ["Writing good prompts and instructions", "Rating answers for helpfulness, accuracy and safety", "Following guidelines carefully"],
        ["Data labelling and quality checks", "Testing AI for mistakes and bias", "Passing assessments and onboarding tests"],
        ["Specialising: coding, language or subject-matter reviewing", "Working steadily with platforms and clients", "Moving toward prompt engineering and AI product roles"]),
    "Python": _d(
        ["Automate tasks and build tools",
         "Build websites and apps",
         "Analyse data and make reports",
         "Build AI and chatbot projects",
         "Take freelance or remote developer work"],
        ["Install Python and write your first program", "Variables and data types", "Input, output and if statements"],
        ["Loops and lists", "Functions", "Files and errors"],
        ["Working with APIs", "Build a small web app", "Git and GitHub"],
        ["Databases", "Build and publish a real project", "Freelancing with Python"]),
    "HTML": _d(
        ["Build web pages and simple websites",
         "Make landing pages for businesses and events",
         "Create email templates and online forms",
         "Start a web development career",
         "Build a personal portfolio page"],
        ["What HTML is and how a web page works", "Your first page: headings, paragraphs, images and links", "Lists, tables and forms"],
        ["Page structure and semantic tags", "Forms and inputs", "Embedding video and maps"],
        ["Making pages accessible", "Building a full multi-section page", "Publishing a page online"],
        ["Building a complete portfolio website", "SEO basics in HTML", "Working on clients' pages"]),
    "JavaScript": _d(
        ["Make web pages interactive",
         "Build web apps and games",
         "Work as a front-end developer",
         "Build mobile and desktop apps with JavaScript tools",
         "Take freelance web projects"],
        ["What JavaScript is and where it runs", "Variables, data types and operators", "Conditions and loops"],
        ["Functions and arrays", "Working with the page: the DOM", "Events: clicks and input"],
        ["Fetching data from APIs", "Building a small app (to-do list or calculator)", "Debugging in the browser"],
        ["Modern JavaScript and modules", "Intro to frameworks like React", "Building and publishing a real project"]),
    "CSS": _d(
        ["Style web pages so they look professional",
         "Make pages work on phones and laptops",
         "Build landing pages and website templates",
         "Work as a front-end or web design freelancer",
         "Add animations and polish"],
        ["What CSS is and how it styles HTML", "Colours, fonts and text", "The box model: margin, padding and borders"],
        ["Layout with Flexbox", "Layout with Grid", "Responsive design for phones"],
        ["Buttons, cards and navigation bars", "Transitions and animations", "Styling forms"],
        ["Reusable styles and design systems", "Performance and clean code", "Building a polished full website"]),
    "Web development": _d(
        ["Build websites and web apps for businesses",
         "Work as a front-end, back-end or full-stack developer",
         "Take freelance website projects locally and abroad",
         "Build your own online products",
         "Apply for remote developer jobs"],
        ["How the web works: browsers, servers and domains", "Your toolkit: editor, browser and Git", "Planning a simple website"],
        ["Building the front end with HTML, CSS and JavaScript", "Making sites mobile-friendly", "Hosting a site online"],
        ["Back-end basics: servers, APIs and databases", "Logins and user accounts", "Connecting front end and back end"],
        ["Building and launching a full web app", "Security and performance basics", "Finding clients and jobs"]),
    "App development": _d(
        ["Build mobile apps for Android and iPhone",
         "Create apps for local businesses and services",
         "Build and sell your own app or tool",
         "Work as a mobile developer or on a team",
         "Take freelance app projects"],
        ["How apps work and the ways to build them", "Choosing a path: no-code, web apps or cross-platform", "Planning an app: users, screens and features"],
        ["Designing app screens", "Building a first simple app", "Testing on a real phone"],
        ["Storing data and connecting to a back end", "User accounts and notifications", "Taking payments such as M-Pesa in an app"],
        ["Publishing to the Google Play Store", "Updates, feedback and maintenance", "Finding clients and pricing app projects"]),
    "Coding basics": _d(
        ["Understand how programs work, with no experience needed",
         "Choose the right first language for your goals",
         "Solve small problems with code",
         "Prepare for web, app, data or AI learning",
         "Take the first step toward a developer career"],
        ["What coding is and what developers do", "Thinking like a programmer: steps and logic", "Your first lines of code"],
        ["Variables, conditions and loops", "Functions and reusing code", "Reading and fixing errors"],
        ["Small projects: calculator, quiz and to-do list", "Using Git and GitHub", "Finding help and learning on your own"],
        ["Choosing your path: web, app, data or AI", "Building a portfolio", "Preparing for freelance work or a job"]),
    "Cyber security": _d(
        ["Protect people and businesses from online threats",
         "Work in security operations, IT support or compliance",
         "Teach staff and families to stay safe online",
         "Prepare for entry-level security certifications",
         "Grow toward roles such as security analyst"],
        ["What cyber security is and why it matters", "Common threats: phishing, malware and scams", "Passwords, two-step login and safe habits"],
        ["How networks and the internet work", "Securing devices, Wi-Fi and accounts", "Backups and recovery"],
        ["Security for small businesses", "Spotting and responding to incidents", "Privacy and data protection basics, including Kenya's rules"],
        ["Entry-level certifications and study plans", "Building a home practice lab", "Finding jobs and freelance security work"]),
    "Ethical hacking": _d(
        ["Test systems with permission to find weaknesses before criminals do",
         "Practise safely in legal labs and capture-the-flag games",
         "Prepare for penetration testing and security analyst roles",
         "Report vulnerabilities responsibly through bug bounty programs",
         "Build skills toward security certifications"],
        ["What ethical hacking is, and the law (Kenya's Computer Misuse and Cybercrimes Act)", "Permission, scope and rules of engagement", "Setting up a safe home lab"],
        ["Networking and Linux basics", "How websites work and common web weaknesses", "Practising on legal training platforms"],
        ["Vulnerability scanning and reading results", "Writing clear security reports", "Capture-the-flag games"],
        ["Responsible disclosure and bug bounty basics", "Certification paths", "Building a career: portfolio and ethics"]),
    "Content creation tips": {
        "possibilities": [
            "Quick, practical tips for making content people watch and share",
            "Ideas for TikTok, Instagram, YouTube and Facebook",
            "Simple phone-only filming, lighting and editing tricks",
            "Hooks, captions and posting routines",
            "Ways to turn content into customers over time",
        ],
        "lessons": {
            "Pack 1: Getting started": ["Choosing your niche and style", "Filming with just a phone", "Lighting and sound on a budget"],
            "Pack 2: Hooks and growth": ["Hooks in the first 3 seconds", "Captions, hashtags and posting times", "A simple weekly posting routine"],
            "Pack 3: From content to customers": ["Offers and calls to action", "Working with brands", "Reviewing your numbers"],
        },
    },
}
SLIDE_COLORS = [("#1E40AF", "#3B82F6"), ("#6D28D9", "#A78BFA"), ("#047857", "#34D399"),
                ("#B45309", "#F59E0B"), ("#BE185D", "#F472B6"), ("#0E7490", "#22D3EE")]

def fmt_usd(v):
    return f"${v:.2f}" if v != int(v) else f"${int(v)}"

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
        "If it is relevant, warn learners about scams that ask them to pay first. "
    )
    if track == "Forex trading":
        p += (
            "Teach concepts and risk management only. Do not give trade signals, buy or sell calls or predictions. "
            "Remind learners that most retail traders lose money and to practise on demo accounts. "
        )
    if track in ("Ethical hacking", "Cyber security"):
        p += (
            "Teach only legal, defensive and permission-based security. Never help attack, access or damage "
            "anyone else's systems, accounts or data, and never write malware or working exploits. "
            "Point learners to legal practice labs and training platforms, and remind them that unauthorised "
            "access is a crime. Politely refuse harmful requests. "
        )
    if track in QUICK:
        p += "Give short, practical tips as a few bullet points, each with one example. "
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
    base = []
    for items in GROUPS.values():
        for t in items:
            base.append((t, EMOJI[t], TAGLINES[t], "Quick tips" if t in QUICK else "Zero to Pro"))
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
    for i, (name, emoji, tag, chip) in enumerate(slides):
        a, b = SLIDE_COLORS[(i if i < n - 1 else 0) % len(SLIDE_COLORS)]
        cells.append(
            f'<div class="hs" style="background:linear-gradient(135deg,{a},{b})">'
            f'<div class="hs-emoji">{emoji}</div>'
            f'<div class="hs-title">{html.escape(name)}</div>'
            f'<div class="hs-sub">{html.escape(tag)}</div>'
            f'<div class="hs-chip">{chip}</div></div>'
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
    is_quick = name in QUICK
    st.markdown(f"### {'What you will learn' if is_quick else 'What you can do with ' + name}")
    if possibilities:
        for p in possibilities:
            st.markdown(f"- {p}")
    else:
        st.write("Full details for this skill are coming soon.")
    if not is_quick:
        st.markdown("### What it can pay")
        if name == "Forex trading":
            st.warning("Forex trading is risky and most retail traders lose money. We teach concepts, risk management and demo practice. We do not give trading signals or promise profits.")
        else:
            st.write("Approximate earnings (estimates, not guarantees) will appear here once verified.")
    st.markdown("### What's inside" if is_quick else "### Your path from Zero to Pro")
    for lvl, items in lessons.items():
        st.markdown(f"**{lvl}**: " + ", ".join(items))
    st.markdown("---")
    usd, kes = price_of(name)
    st.markdown(f"### Unlock {name} for {fmt_usd(usd)} / KES {kes}")
    st.caption("One payment unlocks all the tip packs." if is_quick
               else "One payment unlocks all 4 levels of this skill. Each skill is paid separately.")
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

group_names = list(GROUPS)
for r in range(0, len(group_names), 3):
    row = group_names[r:r + 3]
    cols = st.columns(len(row))
    for col, group in zip(cols, row):
        is_open = st.session_state.open_group == group
        arrow = "▲" if is_open else "▼"
        if col.button(f"{group} {arrow}", key=f"g_{group}", use_container_width=True,
                      type="primary" if is_open else "secondary"):
            st.session_state.open_group = None if is_open else group
            st.rerun()
    if st.session_state.open_group in row:
        group = st.session_state.open_group
        items = GROUPS[group]
        with st.container(border=True):
            usd, kes = PRICES[group]
            st.caption(f"Each skill in this group: {fmt_usd(usd)} / KES {kes}. One payment unlocks everything in that skill.")
            for i in range(0, len(items), 2):
                pair = st.columns(2)
                for pc, t in zip(pair, items[i:i + 2]):
                    if pc.button(f"{EMOJI[t]} {t}", key=f"t_{t}", use_container_width=True):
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
