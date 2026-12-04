"""Remote vacancy discovery. Uses public sources and the existing jobs-table schema."""
import html
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

HEADERS = {"User-Agent": "SkillsAcademy-RemoteJobs/2.1"}
TIMEOUT = (3, 7)
RECHECK_TIMEOUT = (2, 3)
RECHECK_LIMIT = 10
FETCH_WORKERS = 7
RECHECK_WORKERS = 10
MAX_ITEMS_PER_SOURCE = 25
TRACKING_PARAMS = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "source", "ref_src"}
REMOTE = re.compile(r"\b(remote|distributed|work from anywhere|anywhere in the world|home[- ]based)\b", re.I)
ONSITE = re.compile(r"\b(on[- ]site|onsite|in[- ]person|office[- ]based|must relocate)\b", re.I)
TAGS = re.compile(r"<[^>]+>")
RSS = (
    ("We Work Remotely", "https://weworkremotely.com/remote-jobs.rss", "Remote"),
    ("Remote.co", "https://remote.co/remote-jobs/feed/", "Remote"),
    ("RemoteFirstJobs AI", "https://remotefirstjobs.com/rss/jobs/ai.rss",
     "Remote, AI Jobs, Source: RemoteFirstJobs, Age eligibility: Check original listing"),
    ("RemoteFirstJobs Writing", "https://remotefirstjobs.com/rss/jobs/writing.rss",
     "Remote, Writing, Source: RemoteFirstJobs, Age eligibility: Check original listing"),
    ("RemoteFirstJobs Marketing", "https://remotefirstjobs.com/rss/jobs/marketing.rss",
     "Remote, Marketing, Source: RemoteFirstJobs, Age eligibility: Check original listing"),
)
APIS = (
    ("Remotive", "https://remotive.com/api/remote-jobs?limit=100"),
    ("RemoteOK", "https://remoteok.com/api"),
    ("Arbeitnow", "https://www.arbeitnow.com/api/job-board-api"),
)
JSON_FEEDS = (
    ("Dev Remotely Worldwide", "https://devremotely.com/feeds/worldwide.json"),
)


HTML_FEEDS = (("WorkAfro Kenya", "https://workafro.com/remote-jobs-in-kenya/"),)
CATEGORY_RULES = {
    "AI Jobs": ("artificial intelligence", "ai trainer", "ai training", "annotation", "annotator", "llm", "machine learning", "model evaluation", "prompt evaluator", "data and ai"),
    "Writing": ("writer", "writing", "copywriting", "copywriter", "editor", "proofreading", "content writing", "journalist", "communications"),
    "Marketing": ("marketing", "marketer", "seo", "social media", "growth", "paid ads", "advertising", "campaign", "brand"),
    "Design": ("design", "designer", "graphic", "ux", "ui", "figma", "illustration", "creative"),
    "Tech": ("developer", "engineer", "software", "programming", "python", "javascript", "frontend", "backend", "devops", "cybersecurity", "it support", "data platform"),
    "Data Entry": ("data entry", "data annotation", "data labeling", "data labelling", "data collection", "spreadsheet", "virtual assistant", "research assistant"),
}
def category_tags(title, description=""):
    text = (str(title or "") + " " + str(description or "")).casefold()
    categories = [name for name, terms in CATEGORY_RULES.items() if any(term in text for term in terms)]
    if re.search(r"\bai\b", text) and "AI Jobs" not in categories:
        categories.insert(0, "AI Jobs")
    return categories

class _WorkAfroParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.items = []
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href", "")
            if href.startswith("/jobs/") or href.startswith("https://workafro.com/jobs/"):
                link = href if href.startswith("https://") else "https://workafro.com" + href
                self.current = {"link": link, "text": []}
    def handle_data(self, data):
        if self.current is not None:
            self.current["text"].append(data)
    def handle_endtag(self, tag):
        if tag == "a" and self.current is not None:
            title = clean(" ".join(self.current["text"]), 150)
            if title:
                self.items.append({"title": title, "link": self.current["link"]})
            self.current = None

def workafro_items(content):
    parser = _WorkAfroParser()
    parser.feed(content.decode("utf-8", errors="replace") if isinstance(content, bytes) else str(content))
    out, seen = [], set()
    for item in parser.items:
        key = canonical(item["link"])
        if not key or key in seen:
            continue
        seen.add(key)
        cats = category_tags(item["title"])
        tags = ["Remote", "Kenya", "Location eligibility: Kenya", "Age eligibility: Check original listing"] + cats
        out.append(dict(
            title=item["title"],
            description="Remote role listed for people living in Kenya. Review the original WorkAfro listing and employer application page for duties, experience, age eligibility and pay.",
            link=item["link"], platform="WorkAfro (employer-linked listing)",
            tags=", ".join(dict.fromkeys(tags)), pay=""
        ))
        if len(out) >= MAX_ITEMS_PER_SOURCE:
            break
    return out


def clean(value, limit=600):
    return re.sub(r"\s+", " ", TAGS.sub(" ", html.unescape(str(value or "")))).strip()[:limit]


def canonical(url):
    """Normalize tracking noise while preserving meaningful vacancy identifiers."""
    try:
        p = urlsplit(str(url or "").strip())
        if p.scheme not in ("http", "https") or not p.netloc or p.username or p.password:
            return ""
        host = p.hostname.lower() if p.hostname else ""
        if not host:
            return ""
        if p.port and not ((p.scheme == "http" and p.port == 80) or (p.scheme == "https" and p.port == 443)):
            host = f"{host}:{p.port}"
        query = []
        for key, value in parse_qsl(p.query, keep_blank_values=True):
            low = key.lower()
            if low.startswith("utm_") or low in TRACKING_PARAMS:
                continue
            query.append((key, value))
        query.sort()
        return urlunsplit(("https", host, p.path.rstrip("/") or "/", urlencode(query, doseq=True), ""))
    except Exception:
        return ""


def remote(title, desc, location=""):
    text = " ".join((title or "", desc or "", location or ""))
    return bool(REMOTE.search(text)) and not ONSITE.search(text)


def rss_items(content, source, tags):
    root = ET.fromstring(content)
    ns = "{http://www.w3.org/2005/Atom}"
    items = root.findall(".//item") or root.findall(".//" + ns + "entry")
    out = []
    remote_feed = source in (
        "We Work Remotely", "Remote.co", "Upwork", "Remotasks", "Outlier", "Appen",
        "RemoteFirstJobs AI", "RemoteFirstJobs Writing", "RemoteFirstJobs Marketing",
    )
    for item in items[:MAX_ITEMS_PER_SOURCE]:
        title = clean(item.findtext("title") or item.findtext(ns + "title"), 150)
        desc = clean(item.findtext("description") or item.findtext("summary") or item.findtext(ns + "summary"))
        link = item.findtext("link") or ""
        if not link:
            el = item.find(ns + "link")
            link = el.attrib.get("href", "") if el is not None else ""
        if title and canonical(link) and (
            (remote_feed and not ONSITE.search(title + " " + desc)) or remote(title, desc)
        ):
            out.append(dict(title=title, description=desc, link=link, platform=source, tags=tags, pay=""))
    return out


def api_items(source, payload):
    if source == "Remotive":
        rows = payload.get("jobs", []) if isinstance(payload, dict) else []
    elif source == "RemoteOK":
        rows = [x for x in payload if isinstance(x, dict) and x.get("position")] if isinstance(payload, list) else []
    else:
        rows = payload.get("data", []) if isinstance(payload, dict) else []
    out = []
    for x in rows[:MAX_ITEMS_PER_SOURCE]:
        title = clean(x.get("title") or x.get("position"), 150)
        desc = clean(x.get("description") or x.get("description_text") or x.get("company_name"))
        link = x.get("url") or x.get("apply_url") or x.get("job_url") or ""
        loc = clean(x.get("candidate_required_location") or x.get("location") or x.get("job_type"), 120)
        remote_api = source in ("Remotive", "RemoteOK")
        if title and canonical(link) and (
            (remote_api and not ONSITE.search(title + " " + desc + " " + loc)) or remote(title, desc, loc)
        ):
            location_label = loc or "Check original listing"
            details = " | ".join(part for part in (
                f"Location eligibility: {location_label}",
                desc,
            ) if part)
            out.append(dict(
                title=title, description=details, link=link, platform=source,
                tags=f"Remote, Location: {location_label}, Age eligibility: Check original listing",
                pay=clean(x.get("salary") or x.get("salary_range"), 80)
            ))
    return out



def devremotely_items(payload):
    """Parse Dev Remotely's worldwide feed and preserve its location and source link."""
    rows = payload.get("items", []) if isinstance(payload, dict) else []
    out = []
    for item in rows[:MAX_ITEMS_PER_SOURCE]:
        job = item.get("_job") or {}
        title = clean(item.get("title"), 150)
        link = item.get("url") or ""
        location = clean(job.get("location") or "Worldwide feed", 160)
        is_remote = job.get("remote") is True or remote(title, item.get("summary", ""), location)
        if not title or not canonical(link) or not is_remote or ONSITE.search(location):
            continue
        company = clean(job.get("company"), 100)
        summary = clean(item.get("summary") or "", 350)
        details = [
            f"Company: {company}" if company else "",
            f"Location eligibility: {location}",
            f"Work type: {clean(job.get('type'), 40)}" if job.get("type") else "",
            summary,
        ]
        salary = clean(job.get("salary") or "", 80)
        tags = ["Remote", "Worldwide feed", "Age eligibility: Check original listing"]
        if location:
            tags.append("Location: " + location)
        out.append(dict(
            title=title, description=" | ".join(x for x in details if x),
            link=link, platform="Dev Remotely", tags=", ".join(tags), pay=salary
        ))
    return out



def curated_opportunities():
    """Manually reviewed opportunities; exact source links are deduplicated against the jobs table."""
    return [
        dict(
            title="Multilingual Audio Quality Raters (Freelance) — Fuzu Atlas",
            description=(
                "Remote freelance project open to applicants in Kenya. Evaluate AI-translated audio "
                "for translation accuracy, clarity and naturalness. Requires English plus German, "
                "French, Arabic or Spanish, a computer, reliable internet and audio-listening equipment. "
                "A 20-minute unpaid pre-qualification assessment is required. Compensation is per "
                "quality-approved task; rates are communicated before engagement. Apply by 21 Nov 2026. "
                "Check Fuzu's platform eligibility terms before applying."
            ),
            link="https://www.fuzu.com/kenya/jobs/multilingual-audio-quality-raters-freelance-fuzu-atlas",
            platform="Fuzu Atlas",
            tags="Freelance, Remote, Kenya, AI Jobs, Audio Quality, Deadline: 21 Nov 2026, Age eligibility: 18+ platform terms",
            pay="Rate disclosed to shortlisted applicants",
        ),
        dict(
            title="Photo Collection Contributor (Paid AI Project) — Fuzu Atlas",
            description=(
                "Remote short-term photo collection project open to Kenya residents aged 18+. "
                "Requires a smartphone and 24 personal photos; at least 11 accepted photos are "
                "needed to qualify for payment. Advertised compensation is up to approximately "
                "KES 900, depending on accepted photos, plus referral rewards. Review the image "
                "collection and data-use consent terms carefully. Apply by 24 Nov 2026."
            ),
            link="https://www.fuzu.com/kenya/jobs/photo-collection-contributor-paid-ai-project-fuzu-atlas",
            platform="Fuzu Atlas",
            tags="Freelance, Remote, Kenya, AI Jobs, Photo Collection, Deadline: 24 Nov 2026, Age eligibility: 18+",
            pay="Up to approx. KES 900; acceptance-based",
        ),
        dict(
            title="Computer Activity Data Contributor — Loggy3",
            description=(
                "Computer-activity data contribution platform. The official site lists Kenya among "
                "supported countries and states that participation is limited to people over 18. "
                "The application records computer activity and related metadata; review the privacy "
                "and data-use terms before deciding whether to participate. Earnings vary and are "
                "not guaranteed. This is a platform opportunity, not a conventional salaried vacancy."
            ),
            link="https://loggy3.com/",
            platform="Loggy3",
            tags="Freelance, Remote, AI Jobs, Data Contribution, Kenya, Age eligibility: Over 18 required, Platform opportunity",
            pay="Variable; not guaranteed",
        ),
        dict(
            title="Type 20 Handwritten Pages into Word — WorkKE",
            description=(
                "One-time freelance typing task: accurately transcribe 20 handwritten pages into "
                "a clean, well-formatted Microsoft Word document. Client supplies scans or clear "
                "photos. Keep communication and payment on WorkKE escrow. Deadline: 19 Nov 2026."
            ),
            link="https://www.workke.co.ke/job/327a03f2-3804-4e45-97e5-04dfad44c5ff",
            platform="WorkKE",
            tags="Freelance, Kenya, Writing, Data Entry, Typing, Microsoft Word, Deadline: 19 Nov 2026",
            pay="KES 4,300",
        ),
        dict(
            title="Create a Marketing Plan for My Brand — WorkKE",
            description=(
                "One-time freelance marketing project. Prepare a practical brand marketing plan, "
                "recommend suitable channels and activities, and provide guidance for implementation. "
                "Agree scope and timeline with the client; keep communication and payment on WorkKE. "
                "Deadline: 27 Nov 2026."
            ),
            link="https://www.workke.co.ke/job/0108026c-54bc-40dd-b0d6-0de9decc714b",
            platform="WorkKE",
            tags="Freelance, Kenya, Marketing, Social Media Marketing, Brand Promotion, Deadline: 27 Nov 2026",
            pay="KES 5,800",
        ),
        dict(
            title="Type 20 Handwritten Pages into a Word Document — WorkKE",
            description=(
                "Urgent one-time typing task for 20 pages of handwritten messages. Deliver a "
                "faithful Word transcription with all lines included and a neat readable layout. "
                "Keep the material private and communicate and receive payment through WorkKE. "
                "Deadline: 15 Nov 2026."
            ),
            link="https://www.workke.co.ke/job/0b838e2a-0622-4808-8656-ec6d66d0b020",
            platform="WorkKE",
            tags="Freelance, Kenya, Data Entry, Typing, Microsoft Word, Urgent, Deadline: 15 Nov 2026",
            pay="KES 20,000",
        ),
        dict(
            title="Odoo Expert for Ecommerce Website — WorkKE",
            description=(
                "One-time freelance Odoo ecommerce project. Set up or customize an Odoo online "
                "store, configure products, categories and payment methods, and ensure responsive "
                "usability. Client asks for relevant portfolio and estimated timeline. Remote work "
                "or location preferences can be discussed. Deadline: 12 Dec 2026."
            ),
            link="https://www.workke.co.ke/job/330ce79c-d5d5-424e-9748-91f8512fe445",
            platform="WorkKE",
            tags="Freelance, Remote possible, Kenya, Tech, Odoo, Ecommerce, Web Development, Deadline: 12 Dec 2026",
            pay="KES 20,000",
        ),
        dict(
            title="Bulk Document Typing — WorkKE",
            description=(
                "Freelance transcription and document-formatting project for approximately 250 "
                "handwritten pages. Deliver a Word document and Google Docs link, preserve original "
                "formatting, proofread the text and maintain confidentiality. Deadline: 10 Dec 2026."
            ),
            link="https://www.workke.co.ke/job/019c761d-5805-443d-b501-9afeb24bd75d",
            platform="WorkKE",
            tags="Freelance, Kenya, Data Entry, Typing, Microsoft Word, Google Docs, Deadline: 10 Dec 2026",
            pay="KES 5,000",
        ),
        dict(
            title="Remote Graphic Designer (Amazon, Packaging & Brand Creative) — WorkKE",
            description=(
                "Remote full-time design role for commercial Amazon and ecommerce creative, "
                "packaging, print, social media and brand systems. Requires a strong portfolio, "
                "advanced Photoshop and Illustrator, and existing use of AI design tools. "
                "Advertised pay is US$600–900 per month; paid trial is US$150 per week for 2–4 weeks. "
                "Deadline: 6 Dec 2026. The listing says this is a long-term role, not a side gig."
            ),
            link="https://www.workke.co.ke/job/6d7940ec-a714-4855-9a9a-a60d7bc227b2",
            platform="WorkKE",
            tags="Remote, Kenya, Design, Graphic Design, Full-time, Deadline: 6 Dec 2026",
            pay="US$600–900/month; paid trial US$150/week",
        ),
        dict(
            title="Build a Responsive Ecommerce Website — WorkKE",
            description=(
                "Freelance web-development project to build a responsive ecommerce site with "
                "product listings, product pages, shopping cart, checkout, a Kenyan payment option "
                "such as M-Pesa or cards, and an admin area for product management. Requires a "
                "portfolio and experience with frontend development and payment integration. "
                "Deadline: 15 Dec 2026."
            ),
            link="https://www.workke.co.ke/job/de99cd86-fe69-4f00-a0b7-2d9cca990058",
            platform="WorkKE",
            tags="Freelance, Kenya, Remote possible, Tech, Web Development, Ecommerce, Payments, Deadline: 15 Dec 2026",
            pay="KES 30,000",
        ),
        dict(
            title="Online Chatter / Sales Professional — WorkKE",
            description=(
                "Online sales support opportunity with a team. The listing asks for reliable "
                "electricity, internet access and very good spoken English; no previous experience "
                "is stated as required. Confirm working hours, exact duties and payment milestones "
                "with the client through WorkKE before accepting. Deadline: 1 Dec 2026."
            ),
            link="https://www.workke.co.ke/job/d67d6c34-cc4b-4f07-af46-ac0d5b3e27ae",
            platform="WorkKE",
            tags="Freelance, Remote, Kenya, Online Sales, Customer Support, Deadline: 1 Dec 2026",
            pay="KES 3,000",
        ),
        dict(
            title="Tech Engineer for Game Design — WorkKE",
            description=(
                "Freelance software engineering project to help design and build a mobile game. "
                "The client asks for evidence of a previously built game, interactive graphics and "
                "design capability, troubleshooting and IT support. Work is described as ongoing "
                "after an initial performance stage. Deadline: 23 Nov 2026."
            ),
            link="https://www.workke.co.ke/job/afc78754-3c61-469c-8169-5a54f65de145",
            platform="WorkKE",
            tags="Freelance, Kenya, Tech, Game Development, Software Engineering, UI/UX, Deadline: 23 Nov 2026",
            pay="KES 10,000",
        ),
        dict(
            title="Social Media Content Writer for Small Business — WorkKE",
            description=(
                "One-time freelance content package: 10 social captions, 10 content ideas, "
                "five short-form video concepts with hooks and calls to action, plus hashtags and "
                "keywords. Deliver in Google Docs or Word with one revision. Strong English and "
                "social content skills required. Deadline: 19 Sep 2027."
            ),
            link="https://www.workke.co.ke/job/564b8578-c5cb-49e4-8b4e-4d4e5edb115b",
            platform="WorkKE",
            tags="Freelance, Kenya, Writing, Social Media, Content Creation, Canva, Deadline: 19 Sep 2027",
            pay="KES 2,500",
        ),

        dict(
            title="Customer Service Operations Coordinator — Cloverleaf Care",
            description=(
                "Official employer listing. 100% remote full-time role open to applicants located anywhere in Kenya. "
                "Schedule: Monday-Friday, 7:30 PM-4:30 AM EAT (US day shift). Duties include scheduling healthcare "
                "workers, caregiver screening and hiring, client and staff communication, shift staffing, service-platform "
                "administration, phone support, staffing reports, payroll support and HR assistance. Requires 3+ years "
                "of customer-service experience, excellent spoken and written English, strong computer skills, a college "
                "degree, laptop or desktop, webcam, headset, reliable high-speed internet, reliable power and a dedicated "
                "quiet home office. Compensation undisclosed; based on experience and assessments. Apply with resume and "
                "cover letter; employer asks candidates to apply only once. Reported closing date: 26 Nov 2026. Employer "
                "age minimum not stated; listed for the adult 18+ Skills Academy audience."
            ),
            link="https://careers.cloverleafcare.com/p/39f1327bb63e-customer-service-operations-coordinator-kenya-non-it-remote",
            platform="Cloverleaf Care (official employer careers page)",
            tags="Remote, Full-time, Kenya, Customer Service, Operations, Healthcare, HR Support, Deadline: 26 Nov 2026, Age eligibility: Employer minimum not stated; adult 18+ marketplace audience",
            pay="Undisclosed",
        ),
        dict(
            title="Mandarin-English Interpreter — Kreato Global",
            description=(
                "Official employer opening. 100% remote independent-contractor role; employer advertises work from "
                "anywhere. Interpret live telephone conversations between Mandarin and English while maintaining "
                "accuracy, confidentiality and impartiality. Requires native Mandarin and C1/C2 English; prior "
                "interpreting experience is not required. Three weeks of paid training are provided. Full-time option: "
                "9 hours/day, 5 days/week; part-time option: 4.5 hours/day, 5 days/week. Shifts align with Pacific Time "
                "and may fall overnight in Kenya. Published compensation: USD 7 per logged-in hour; payment terms NET10. "
                "Payout channel and fees are not stated. Application requires a resume, LinkedIn URL, language and country "
                "details, and explicit confirmation that the applicant is 18 or older. Reported closing date: 27 Nov 2026."
            ),
            link="https://kreatolanguagegroupllc.applytojob.com/apply/8G2FfwaQci/MandarinEnglish-Interpreter",
            platform="Kreato Global (official career page)",
            tags="Remote, International, Freelance, Language Services, Mandarin, English, Paid Training, Pay: USD 7/hour, Deadline: 27 Nov 2026, Age eligibility: 18+ confirmed in application",
            pay="USD 7 per logged-in hour; NET10",
        ),
        dict(
            title="Project-Based Graphic Designer — 20four7VA (CPT-11728)",
            description=(
                "Official employer listing. Remote independent-contractor project open to offshore applicants worldwide, "
                "including Kenya (region preference: Any). Initial scope is 10 hours, with possible additional projects "
                "and quarterly engagements. Create and refresh retreat campaign graphics, social banners, flyers, posters, "
                "website visuals, brand assets, lead magnets and reusable Canva templates for Facebook, Instagram, YouTube "
                "and LinkedIn. Requires strong Canva and graphic-design skills, branding and social-media design experience, "
                "good layout and typography judgement, organized file handling, independent work and communication. "
                "Schedule is 10 hours/week, Monday-Friday, flexible around PST. Employer advertises competitive rates and "
                "weekly payments but does not publish a numeric rate or payout channel. Reported closing date: 2 Dec 2026. "
                "Employer age minimum not stated; listed for the adult 18+ Skills Academy audience."
            ),
            link="https://20four7va.breezy.hr/p/9510c7bbcc34-cpt-11728-project-based-graphic-designer",
            platform="20four7VA (official Breezy HR listing)",
            tags="Remote, Worldwide, Freelance, Project-based, Graphic Design, Canva, Social Media, 10 hours/week, Weekly payments advertised, Deadline: 2 Dec 2026, Age eligibility: Employer minimum not stated; adult 18+ marketplace audience",
            pay="Competitive rate; amount undisclosed",
        ),
        dict(
            title="Customer Service Agent — TalentPop",
            description=(
                "Official TalentPop careers page shows a full-time remote Customer Service Agent opening and lists Kenya among its work-from-anywhere countries. Duties include responding to customer tickets by email and live chat, answering phone calls, managing multiple cases, communicating with clients and teams, and improving customer experience. Requires at least one year of customer-service experience, 25 Mbps upload and download, a backup ISP, and a reliable PC with webcam (minimum Core i3 and 8 GB RAM; tablets, Chromebooks and smartphones are not accepted). Great Kenyan Jobs reported a posting date of 9 Nov 2026 and a closing date of 23 Nov 2026; the employer's own page does not display a closing date. Pay, payout route and fees are not published. Employer minimum age not stated; listed for the adult 18+ Skills Academy audience."
            ),
            link="https://talentpop.com/jobs/customer-service-agent",
            platform="TalentPop (official careers page)",
            tags="Remote, Full-time, Kenya, Customer Service, E-commerce, Deadline: 23 Nov 2026 (third-party listing), Age eligibility: Employer minimum not stated; adult 18+ marketplace audience",
            pay="Undisclosed",
        ),
        dict(
            title="Customer Service & Dispatch Coordinator (HVAC & Trades) — Pavago",
            description=(
                "Official Workable application is live for a full-time remote role recruiting in Kenya and South Africa. Support a US-based home-services business during US Eastern business hours: handle inbound calls, emails and chats; schedule and dispatch HVAC, plumbing and electrical technicians; maintain ServiceTitan or similar CRM records; track booking and dispatch KPIs; and support service-plan upselling. Requires 2+ years of customer service and dispatching experience in HVAC, plumbing, electrical or related home services, hands-on technician scheduling, ServiceTitan or similar, strong English, and a reliable remote setup. The official application form states a salary range of USD 1,000–1,400 per month. Employer has not published a closing date or first-posted date; first verified 19 Nov 2026. The US client is not named. Payout route, fees and employer minimum age are not stated; listed for the adult 18+ Skills Academy audience."
            ),
            link="https://apply.workable.com/pavago/j/6AF9DE513A/",
            platform="Pavago (official Workable application)",
            tags="Remote, Full-time, Kenya, South Africa, Customer Service, Dispatch, HVAC, Plumbing, Electrical, ServiceTitan, Pay: USD 1,000–1,400/month, Deadline: Not published, Age eligibility: Employer minimum not stated; adult 18+ marketplace audience",
            pay="USD 1,000–1,400/month",
        ),
        dict(
            title="Civil 3D Site Designer — Outsourcing Advantage",
            description=(
                "Official Workable opening, shown as posted 10 days before 19 Nov 2026, for a full-time remote role with Kenya explicitly listed among eligible countries. Support US residential and multifamily development projects by designing site grading, drainage, stormwater management and utility systems; prepare Civil 3D surfaces, contours, profiles, feature lines and construction drawings. Requires strong hands-on Autodesk Civil 3D and civil site-development experience, engineering calculations, hydrology, drainage, stormwater and utilities; familiarity with New York stormwater requirements is preferred. Employer describes the salary as competitive and says payments are weekly, but publishes no amount or payout channel. No deadline, application fee or minimum age is published. Listed for the adult 18+ Skills Academy audience."
            ),
            link="https://apply.workable.com/osa/j/65560F191E",
            platform="Outsourcing Advantage (official Workable careers page)",
            tags="Remote, Full-time, Kenya, Civil 3D, CAD, Civil Engineering, Stormwater, Utilities, Weekly payments advertised, Pay: Undisclosed, Deadline: Not published, Age eligibility: Employer minimum not stated; adult 18+ marketplace audience",
            pay="Undisclosed; competitive salary and weekly payments advertised",
        ),

        dict(
            title="AI Conversation Recording Contributor — Lingala — RWS TrainAI",
            description=(
                "Official RWS TrainAI Lever listing. Remote freelance/temporary project open to applicants based in "
                "Nairobi, Mombasa, Kisumu, Nakuru, Eldoret or Thika; work from home. Collect natural Lingala speech, "
                "complete individual or two-person conversation tasks, and annotate recordings and metadata for speech-AI "
                "evaluation. Requires native-level Lingala, advanced English, reliable internet, a quiet recording space "
                "and a microphone or headset; prior recording or annotation experience is helpful but not required. "
                "Approx. 2–4 hours/day; project duration is to be confirmed. Published rate: USD 8/hour. RWS describes "
                "payments as timely and reliable, but payout route, fees and threshold are not published. The official "
                "application asks applicants to confirm they are 18+. Employer posting date and deadline are not published; "
                "first verified 20 Nov 2026."
            ),
            link="https://jobs.lever.co/rws/85391c81-c47b-4a63-8d0f-78ff454f2f32",
            platform="RWS TrainAI (official Lever application)",
            tags="Remote, Freelance, Temporary, Kenya, AI Jobs, Lingala, Speech Recording, Data Annotation, Pay: USD 8/hour, Deadline: Not published, Age eligibility: Application asks for 18+ confirmation",
            pay="USD 8/hour",
        ),
        dict(
            title="Audio Recording Contributor — Kenya (Paid AI Project) — Fuzu Atlas",
            description=(
                "Fuzu Atlas listing for a remote short-term freelance AI audio-collection project open to Kenya-based "
                "participants. Record 12 natural English voice clips of 45–60 seconds each over four days (three daily), "
                "following prompts and recording-quality instructions. A smartphone with good audio quality, reliable "
                "internet and clear spoken English are required; no prior experience is stated as necessary. Payment is "
                "KES 389 only when all 12 recordings are approved; recordings cannot be redone or resubmitted. Referral "
                "reward is KES 65 for each referred participant who completes the project and has all 12 recordings "
                "approved. Posted 23 Oct 2026; apply by 24 Nov 2026. Fuzu's current Service Terms require users to be at "
                "least 18. Payout route, processing time, fees and any payment threshold beyond approval of all 12 clips "
                "are not published. Review the project agreement and recording/data-use consent before participation."
            ),
            link="https://www.fuzu.com/kenya/jobs/audio-recording-contributor-kenya-paid-project-fuzu-atlas",
            platform="Fuzu Atlas (official Fuzu opportunity listing)",
            tags="Remote, Freelance, Short-term, Kenya, AI Jobs, Audio Collection, English, Smartphone, Pay: KES 389 per 12 approved recordings, Deadline: 24 Nov 2026, Age eligibility: Fuzu terms require 18+",
            pay="KES 389 for 12 approved recordings; KES 65 per qualifying referral",
        ),
        dict(
            title="Web & Graphic Designer — Kaai Innovations",
            description=(
                "Official Kaai Innovations careers vacancy, corroborated by the employer's LinkedIn hiring post. Nairobi, "
                "Kenya; hybrid or remote arrangement. Design responsive websites, landing pages and web-application "
                "interfaces; create Figma wireframes, prototypes and high-fidelity UI; maintain reusable design systems; "
                "prepare developer handoffs; and produce brand, campaign, social-media, presentation and print graphics. "
                "Requires 3+ years of professional web, UI or digital-design experience, strong Figma skills, and a portfolio "
                "showing real web/UI and graphic-design work. Responsive design, typography, design systems and independent "
                "translation of business requirements are important. SaaS/dashboard design, WordPress/Elementor/Webflow, "
                "basic HTML/CSS and motion graphics are useful extras. Apply by emailing careers@kaai.co.ke with a CV, "
                "portfolio and relevant work examples. Pay, contract type, payout details, posting date and deadline are not "
                "published; first verified 20 Nov 2026. Employer minimum age is not stated; listed for the adult 18+ "
                "Skills Academy audience."
            ),
            link="https://kaai.co.ke/careers/web-graphic-designer",
            platform="Kaai Innovations (official careers page)",
            tags="Hybrid, Remote, Kenya, Web Design, Graphic Design, UI/UX, Figma, Design Systems, 3+ years experience, Pay: Undisclosed, Deadline: Not published, Age eligibility: Employer minimum not stated; adult 18+ marketplace audience",
            pay="Undisclosed",
        ),
        dict(
            title="Sales Specialist — Semscale",
            description=(
                "Fuzu-hosted opportunity with Semscale. Remote and explicitly open to applicants in Kenya. "
                "Build prospect lists and identify decision-makers in the US, Europe and UK; carry out lead "
                "generation, prospect research, data enrichment and cold outreach; maintain targeted ICP lists "
                "and CRM records. Requires 1–2 years of lead-generation, sales-prospecting or cold-calling "
                "experience; familiarity with LinkedIn Sales Navigator, Apollo, Lusha or Apify; understanding "
                "of lead-generation automation, web scraping and email discovery; and basic Pipedrive or HubSpot. "
                "A laptop and stable internet are required. Fuzu posted the role on 16 Nov 2026 and states an "
                "application deadline of 14 Dec 2026. BrighterMonday separately lists the same role as full-time; "
                "Fuzu does not display a contract type. Salary, payment schedule, payout route and fees are not "
                "published. Recruiter contact shown: judith@semscale.com. Employer minimum age is not stated; "
                "Fuzu Service Terms require users to be at least 18."
            ),
            link="https://www.fuzu.com/kenya/jobs/sales-specialist-semscale",
            platform="Fuzu (Semscale employer listing)",
            tags="Remote, Kenya, Sales, Lead Generation, Prospecting, CRM, Data Enrichment, Deadline: 14 Dec 2026, Age eligibility: Fuzu terms require 18+; employer minimum not stated",
            pay="Undisclosed",
        ),
        dict(
            title="QA Specialist — Web Applications & Integrations — Kinnovarone",
            description=(
                "Official Kinnovarone careers vacancy; Fuzu's live listing explicitly marks the role remote and "
                "open to applicants in Kenya. Test web applications, APIs and connected systems; create test "
                "plans and cases; perform functional, integration, regression and end-to-end testing; document "
                "defects; verify fixes; and support release readiness. Requires 2–3 years of hands-on software "
                "QA/testing experience, web-application testing, API/integration testing, test planning and defect "
                "tracking. Postman, Jira and Swagger are relevant; Selenium, Playwright, Cypress, SQL, Azure or "
                "AWS are advantages. A degree or diploma is an advantage but not required; the employer says "
                "self-taught candidates and people with practical experience may apply. Fuzu posted 17 Nov 2026 "
                "and states a deadline of 30 Dec 2026. Salary, payment schedule, payout route and fees are not "
                "published. Employer minimum age is not stated; Fuzu Service Terms require users to be at least 18."
            ),
            link="https://kinnovarone.com/careers/qa-specialist",
            platform="Kinnovarone (official careers page; Kenya eligibility listed on Fuzu)",
            tags="Remote, Full-time, Kenya, Software QA, Web Applications, API Testing, Integration Testing, Postman, Jira, Deadline: 30 Dec 2026, Age eligibility: Fuzu terms require 18+; employer minimum not stated",
            pay="Undisclosed",
        ),
        dict(
            title="Operations Team Manager — Fuzu Atlas",
            description=(
                "Fuzu-hosted remote role explicitly open to applicants in Kenya. Lead day-to-day delivery across "
                "AI evaluation, data-annotation and quality-review programmes; manage evaluator teams, delivery "
                "quality, staffing and utilisation; investigate performance issues; run root-cause analysis; "
                "improve workflows and automation; and own operational dashboards and reporting. The listing "
                "states a bachelor's degree and 10+ years of relevant professional experience, including at least "
                "5 years managing large-scale operations. The role oversees 100–200+ evaluators and works with "
                "global programme, product, engineering, workforce and learning teams. Posted 13 Nov 2026; "
                "apply by 23 Nov 2026. Salary, contract type, payment schedule and payout route are not published. "
                "Employer minimum age is not stated; Fuzu Service Terms require users to be at least 18."
            ),
            link="https://www.fuzu.com/kenya/jobs/operations-team-manager-fuzu-atlas-d8085c0f",
            platform="Fuzu Atlas (official Fuzu opportunity listing)",
            tags="Remote, Kenya, AI Operations, Data Annotation, Quality Assurance, Workforce Management, Operations Leadership, Deadline: 23 Nov 2026, Age eligibility: Fuzu terms require 18+; employer minimum not stated",
            pay="Undisclosed",
        ),
        dict(
            title="Lead, Humanitarian Advocacy — Save the Children International",
            description=(
                "Official Save the Children International vacancy. Permanent full-time role with hybrid/remote "
                "working options, based in any approved SCI office; Kenya is an approved office location, subject "
                "to the applicant having the right to work in the country of employment. The role leads humanitarian "
                "advocacy during major and complex emergencies, develops policy positions and strategies, conducts "
                "horizon scanning, represents the organisation with governments, UN agencies and donors, supports "
                "media engagement, and coaches advocacy colleagues. Requires a master's degree or equivalent "
                "professional experience, extensive leadership in humanitarian advocacy, strong knowledge of "
                "humanitarian access, protection, displacement, conflict and international humanitarian law, senior "
                "external representation, strategic analysis and spokesperson experience. Up to 30% international "
                "travel. Official page posted 12 Nov 2026; deadline 26 Nov 2026 at 23:59 UTC. Salary, payment "
                "schedule and payout route are not published. The employer says it does not charge recruitment "
                "fees. Employer minimum age is not stated."
            ),
            link="https://www.savethechildren.net/careers/apply/details?jid=18064",
            platform="Save the Children International (official careers page)",
            tags="Hybrid, Remote, Global, Kenya via approved SCI office, Humanitarian Advocacy, Policy, Permanent, Full-time, Deadline: 26 Nov 2026, Age eligibility: Employer minimum not stated; adult 18+ marketplace audience",
            pay="Undisclosed",
        ),

        dict(
            title="Finance Officer (Payments & Treasury) — GiveDirectly",
            description=(
                "Fuzu-hosted employer application listing, corroborated by a separate listing that states Kenya is "
                "among the countries where GiveDirectly can employ candidates directly. Remote and explicitly open "
                "to applicants in Kenya. Run multi-country payment cycles; prepare, validate and issue payments; "
                "reconcile bank and mobile-money statements; investigate failed payments; support cash forecasting "
                "and FX; coordinate with banks and mobile-money operators; improve payment SOPs and controls; and "
                "use automation and AI tools to improve accuracy and reporting. Requires a bachelor's degree in "
                "finance/accounting or equivalent experience, 2+ years in accounting or finance including at least "
                "1 year running payments, strong numerical skills, advanced Excel or Google Sheets, and familiarity "
                "with finance/payment systems. Posted 16 Nov 2026; Fuzu states an application deadline of 23 Nov 2026. "
                "Salary, contract type, payment schedule, payout route, fees and employer minimum age are not "
                "published. Fuzu Service Terms require users to be at least 18."
            ),
            link="https://www.fuzu.com/kenya/jobs/finance-officer-payments-treasury-givedirectly-inc",
            platform="Fuzu (GiveDirectly employer listing)",
            tags="Remote, Kenya, Finance & FinTech, Payments, Treasury, Mobile Money, Excel, Automation, AI Tools, Posted: 16 Nov 2026, Deadline: 23 Nov 2026, Pay: Undisclosed, Age eligibility: Employer minimum not stated; Fuzu terms require 18+",
            pay="Undisclosed",
        ),
        dict(
            title="Program Manager, Transforming Lives Through Nutrition (TLTN) — Vitamin Angels",
            description=(
                "Fuzu-exclusive employer listing and application page. Remote, full-time independent-contractor role "
                "based in Kenya, supporting the Transforming Lives Through Nutrition consortium and Anglophone Africa "
                "country teams. Coordinate consortium governance, meetings, commitments, risks and action tracking; "
                "support implementation planning and country teams in Kenya, Ghana, Nigeria and Zambia; monitor "
                "programme data through DHIS2; quality-review country outputs; coordinate monitoring, evaluation and "
                "learning inputs; prepare donor reports and stakeholder briefs; and support government and partner "
                "engagement. Requires a master's degree in public health, nutrition, international development, "
                "project management or a related discipline, 5–7 years managing or coordinating multi-country "
                "public-health or nutrition programmes, consortium and donor-funded programme experience, M&E "
                "knowledge, strong written English and regional/international travel availability. Posted 27 Oct "
                "2026; Fuzu states an application deadline of 30 Nov 2026. Compensation, payout schedule, route, "
                "fees and employer minimum age are not published. Fuzu Service Terms require users to be at least 18."
            ),
            link="https://www.fuzu.com/kenya/jobs/program-manager-transforming-lives-through-nutrition-tltn-a-leading-global-health-and-nutrition-organization",
            platform="Fuzu (Vitamin Angels employer listing)",
            tags="Remote, Kenya, Independent Contractor, Full-time, Programme Management, Public Health, Nutrition, DHIS2, Monitoring & Evaluation, Donor Reporting, Posted: 27 Oct 2026, Deadline: 30 Nov 2026, Pay: Undisclosed, Age eligibility: Employer minimum not stated; Fuzu terms require 18+",
            pay="Undisclosed",
        ),
    ]

def _download_source(source, url, kind, tags=""):
    """Fetch and parse one source; a bad source never blocks the others."""
    try:
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        if response.status_code != 200:
            return source, [], f"HTTP {response.status_code}"
        if kind == "rss":
            jobs = rss_items(response.content, source, tags)
        elif kind == "html":
            jobs = workafro_items(response.content)
        elif kind == "json":
            jobs = devremotely_items(response.json())
        else:
            jobs = api_items(source, response.json())
        return source, jobs, None
    except Exception as exc:
        return source, [], f"{type(exc).__name__}: {exc}"


def discover_remote_jobs(db_all, db_insert, db_update, uid, now, logger):
    """Discover sources concurrently, isolate failures, deduplicate, and never delete history."""
    existing = {
        canonical(x.get("link")): x
        for x in db_all("jobs", {"select": "id,link,tags"})
        if canonical(x.get("link"))
    }
    sources = [(name, url, "rss", tags) for name, url, tags in RSS]
    sources += [(name, url, "api", "") for name, url in APIS]
    sources += [(name, url, "json", "") for name, url in JSON_FEEDS]
    sources += [(name, url, "html", "") for name, url in HTML_FEEDS]
    downloaded = curated_opportunities()
    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
        futures = {
            pool.submit(_download_source, name, url, kind, tags): name
            for name, url, kind, tags in sources
        }
        for future in as_completed(futures):
            source = futures[future]
            try:
                name, jobs, error = future.result()
                if error:
                    logger.warning("Job source %s skipped: %s", name, error)
                downloaded.extend(jobs)
            except Exception:
                logger.exception("Unexpected source failure: %s", source)

    added_jobs = []
    for job in downloaded:
        inferred = category_tags(job.get("title"), job.get("description"))
        if inferred:
            job["tags"] = ", ".join(dict.fromkeys((job.get("tags") or "").split(",") + inferred))
        key = canonical(job["link"])
        if not key or key in existing:
            continue
        row = dict(
            id=uid(), title=job["title"], platform=job["platform"], link=job["link"],
            pay=job["pay"], description=job["description"],
            tags=job["tags"] + ", Status: Source listed", posted_ts=now()
        )
        try:
            db_insert("jobs", row)
        except Exception:
            logger.exception("Could not save discovered listing from %s", job["platform"])
            continue
        existing[key] = row
        added_jobs.append(row)

    logger.info(
        "Discovery added %d remote listings; retained %d existing rows; %d sources checked",
        len(added_jobs), len(existing), len(sources)
    )
    return added_jobs


def _check_link(row):
    try:
        response = requests.get(
            row["link"], headers=HEADERS, timeout=RECHECK_TIMEOUT,
            allow_redirects=True, stream=True
        )
        code = response.status_code
        response.close()
        if code in (404, 410):
            label = f"Status: Link returned {code}"
        elif 200 <= code < 400:
            label = "Status: Link reachable - availability not guaranteed"
        else:
            label = "Status: Verification inconclusive"
        return row, label, None
    except Exception as exc:
        return row, "Status: Verification inconclusive", f"{type(exc).__name__}: {exc}"


def recheck_existing_jobs(db_all, db_update, logger, now_fn=None):
    """Recheck a rotating batch concurrently; update labels only and never delete rows."""
    rows = db_all("jobs", {"select": "id,link,tags,posted_ts", "order": "posted_ts.asc"})
    rows = [r for r in rows if "Status: Archived" not in (r.get("tags") or "")]
    if not rows:
        return 0
    start = 0
    if now_fn:
        start = (int(now_fn() // (6 * 3600)) * RECHECK_LIMIT) % len(rows)
    count = min(RECHECK_LIMIT, len(rows))
    selected = rows[start:start + count] + rows[:max(0, start + count - len(rows))]
    selected = [row for row in selected if canonical(row.get("link"))]
    checked = 0

    with ThreadPoolExecutor(max_workers=RECHECK_WORKERS) as pool:
        futures = [pool.submit(_check_link, row) for row in selected]
        for future in as_completed(futures):
            try:
                row, label, error = future.result()
                if error:
                    logger.warning("Link check inconclusive for job %s: %s", row.get("id"), error)
                old_tags = row.get("tags") or ""
                tags = re.sub(r",?\s*Status: [^,]+", "", old_tags).strip(" ,")
                previous_404 = re.search(r"Status: Link returned (404|410)", old_tags)
                if label in ("Status: Link returned 404", "Status: Link returned 410"):
                    if previous_404 and previous_404.group(1) == label.rsplit(" ", 1)[-1]:
                        label = "Status: Archived automatically - confirmed unavailable"
                    else:
                        label = label + " - first check"
                updated = (tags + ", " + label).strip(", ")
                if updated != (row.get("tags") or ""):
                    try:
                        db_update("jobs", {"id": row["id"]}, {"tags": updated})
                    except Exception:
                        logger.exception("Could not update status for retained job %s", row.get("id"))
                        continue
                checked += 1
            except Exception:
                logger.exception("Unexpected recheck failure")
    logger.info("Rechecked %d of %d selected retained jobs; deleted 0", checked, len(selected))
    return checked
