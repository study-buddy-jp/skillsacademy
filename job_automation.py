"""
jobs_automation.py — auto-discover remote jobs from public RSS feeds.
Imported by main.py via fetch_rss_jobs() / recheck_job_listings().
"""
import re
import time
import uuid
import xml.etree.ElementTree as ET

try:
    import requests
except ImportError:
    requests = None

# ── Category inference ────────────────────────────────────────────
CATEGORY_TERMS = {
    "AI Jobs":    ("artificial intelligence", " ai ", "ai trainer", "annotation", "annotator",
                   "llm", "machine learning", "data labeling", "outlier", "remotasks", "appen", "loggy"),
    "Writing":    ("writing", "writer", "copywriting", "copywriter", "content writer",
                   "technical writer", "proofreading", "editor", "transcription"),
    "Marketing":  ("marketing", "social media", "seo", "affiliate", "growth",
                   "digital campaign", "email marketing", "community manager"),
    "Design":     ("design", "designer", "graphic", "illustration", "ui/ux", "figma",
                   "video editing", "video editor", "motion graphics"),
    "Tech":       ("developer", "software", "programming", "engineer", "python",
                   "javascript", "typescript", "web development", "frontend", "backend",
                   "full stack", "devops", "cybersecurity"),
    "Data Entry": ("data entry", "data annotation", "data labeling", "data collection",
                   "spreadsheet", "virtual assistant", "research assistant"),
    "Freelance":  ("freelance", "remote", "contract", "part-time", "flexible"),
}


def categories_for_job(title, description="", platform="", tags=""):
    text = f" {title} {description} {platform} {tags} ".lower()
    matched = []
    for cat, terms in CATEGORY_TERMS.items():
        if any(t in text for t in terms):
            matched.append(cat)
    return ",".join(matched) if matched else "Remote,Freelance"


RSS_FEEDS = [
    {"platform": "RemoteOK",         "url": "https://remoteok.com/remote-jobs.rss",                           "tags": "Remote,Tech"},
    {"platform": "We Work Remotely", "url": "https://weworkremotely.com/remote-jobs.rss",                     "tags": "Remote,Tech"},
    {"platform": "Remotasks",        "url": "https://www.remotasks.com/en/jobs.rss",                          "tags": "AI Jobs,Data Entry"},
    {"platform": "Outlier",          "url": "https://app.outlier.ai/en/experts/opportunities.rss",             "tags": "AI Jobs,Writing"},
    {"platform": "Appen",            "url": "https://jobs.appen.com/rss/jobs.rss",                             "tags": "AI Jobs,Data Entry"},
    {"platform": "Upwork",           "url": "https://www.upwork.com/ab/feed/jobs/rss?q=remote+freelance&sort=recency", "tags": "Remote,Freelance"},
    {"platform": "Freelancer",       "url": "https://www.freelancer.com/rss/jobs.xml",                         "tags": "Remote,Freelance"},
]

# Fallback static jobs — always seeded when the DB has fewer than 5 jobs.
# These are real recurring opportunities on these platforms.
STATIC_JOBS = [
    {"title": "AI Trainer — Rate English conversations", "platform": "Outlier", "link": "https://app.outlier.ai/en/experts/opportunities", "pay": "USD 15–45/hr", "description": "Review and rate AI model conversations to improve response quality. Flexible hours, work from home.", "tags": "AI Jobs,Writing,Remote"},
    {"title": "Data Annotation — Label images and text", "platform": "Remotasks", "link": "https://www.remotasks.com", "pay": "USD 5–20/hr", "description": "Annotate images, text and audio to train machine learning models. No experience needed — full training provided.", "tags": "AI Jobs,Data Entry,Remote"},
    {"title": "Freelance Transcriptionist", "platform": "Upwork", "link": "https://www.upwork.com/freelance-jobs/transcription/", "pay": "USD 10–30/hr", "description": "Transcribe audio recordings to text. Work on your own schedule.", "tags": "Writing,Remote,Freelance"},
    {"title": "Social Media Manager (Remote)", "platform": "We Work Remotely", "link": "https://weworkremotely.com/remote-jobs/search?term=social+media", "pay": "USD 20–50/hr", "description": "Manage social media accounts for businesses and brands globally. Post content, respond to followers, grow engagement.", "tags": "Marketing,Remote,Freelance"},
    {"title": "Virtual Assistant — General Admin", "platform": "Freelancer", "link": "https://www.freelancer.com/jobs/virtual-assistant/", "pay": "USD 8–25/hr", "description": "Handle emails, scheduling, research and data entry remotely for businesses. Great starting point for beginners.", "tags": "Data Entry,Remote,Freelance"},
    {"title": "Video Editor for YouTube Channels", "platform": "Upwork", "link": "https://www.upwork.com/freelance-jobs/video-editing/", "pay": "USD 15–60/hr", "description": "Edit short-form and long-form videos for YouTube creators. Skills: CapCut, Premiere, or DaVinci Resolve.", "tags": "Design,Remote,Freelance"},
    {"title": "Graphic Designer — Social media graphics", "platform": "Freelancer", "link": "https://www.freelancer.com/jobs/graphic-design/", "pay": "USD 10–40/hr", "description": "Create eye-catching graphics, logos and social media posts for clients worldwide. Canva/Figma skills welcome.", "tags": "Design,Remote,Freelance"},
    {"title": "Content Writer — Blog articles", "platform": "Upwork", "link": "https://www.upwork.com/freelance-jobs/article-writing/", "pay": "USD 15–50/hr", "description": "Write SEO articles, blog posts and website copy for businesses. Good English required.", "tags": "Writing,Remote,Freelance"},
    {"title": "AI Prompt Engineer (Entry Level)", "platform": "RemoteOK", "link": "https://remoteok.com/remote-ai-jobs", "pay": "USD 20–60/hr", "description": "Design, test and refine AI prompts for LLMs like GPT and Claude. Growing field with strong demand.", "tags": "AI Jobs,Tech,Remote"},
    {"title": "Customer Support Representative (Remote)", "platform": "We Work Remotely", "link": "https://weworkremotely.com/remote-jobs/search?term=customer+support", "pay": "USD 12–25/hr", "description": "Provide email and chat support to customers globally. Flexible schedule.", "tags": "Remote,Freelance"},
]

NAMESPACES = {
    "content": "http://purl.org/rss/1.0/modules/content/",
    "dc":      "http://purl.org/dc/elements/1.1/",
    "atom":    "http://www.w3.org/2005/Atom",
}


def _text(el, tag, ns=None):
    child = el.find(tag) if not ns else el.find(f"{{{NAMESPACES[ns]}}}{tag}")
    if child is None:
        return ""
    return (child.text or "").strip()


def _strip_html(s):
    return re.sub(r"<[^>]+>", " ", s or "").strip()[:600]


def _fetch_feed(feed, logger):
    """Fetch one RSS feed; return list of raw job dicts."""
    if requests is None:
        return []
    try:
        r = requests.get(feed["url"], timeout=15,
                         headers={"User-Agent": "SkillsAcademy/1.0 (+https://skillsacademy.app)"})
        if r.status_code != 200:
            logger.warning(f"RSS {feed['platform']}: HTTP {r.status_code}")
            return []
        root = ET.fromstring(r.content)
    except Exception as e:
        logger.warning(f"RSS {feed['platform']} fetch error: {e}")
        return []

    jobs = []
    channel = root.find("channel")
    items = channel.findall("item") if channel is not None else root.findall(".//item")
    for item in items[:30]:
        title = _text(item, "title") or _text(item, "title", "atom")
        link  = _text(item, "link")
        if not link:
            # atom:link
            el = item.find(f"{{{NAMESPACES['atom']}}}link")
            if el is not None:
                link = el.get("href", "")
        desc  = _text(item, "description") or _text(item, "summary", "atom")
        desc  = _strip_html(desc)
        if not title or not link or not link.startswith("http"):
            continue
        jobs.append({
            "title":       title[:150],
            "link":        link[:500],
            "description": desc,
            "platform":    feed["platform"],
            "tags":        feed["tags"],
        })
    return jobs


def discover_remote_jobs(db_all_fn, db_insert_fn, db_update_fn, uid_fn, now_fn, logger):
    """
    Pull jobs from all RSS feeds, deduplicate by link, insert new ones.
    Also seeds static fallback jobs if DB has fewer than 5 entries.
    Returns list of newly-inserted job dicts.
    """
    # Load existing links for dedup
    existing = db_all_fn("jobs", {"select": "link,id"}) or []
    seen_links = {r["link"] for r in existing if r.get("link")}
    total_existing = len(existing)

    new_jobs = []

    # Seed static jobs when the board is empty or nearly empty
    if total_existing < 5:
        for sj in STATIC_JOBS:
            if sj["link"] in seen_links:
                continue
            seen_links.add(sj["link"])
            job = {
                "id":          uid_fn(),
                "title":       sj["title"],
                "platform":    sj["platform"],
                "link":        sj["link"],
                "pay":         sj.get("pay", ""),
                "description": sj["description"],
                "tags":        sj["tags"],
                "posted_ts":   now_fn(),
            }
            try:
                db_insert_fn("jobs", job)
                new_jobs.append(job)
            except Exception as e:
                logger.warning(f"Static job insert failed: {e}")
        logger.info(f"jobs_automation: seeded {len(new_jobs)} static jobs")

    # Try live RSS feeds
    rss_added = 0
    for feed in RSS_FEEDS:
        raw = _fetch_feed(feed, logger)
        for r in raw:
            if r["link"] in seen_links:
                continue
            seen_links.add(r["link"])
            auto_tags = categories_for_job(r["title"], r["description"], r["platform"], r["tags"])
            job = {
                "id":          uid_fn(),
                "title":       r["title"],
                "platform":    r["platform"],
                "link":        r["link"],
                "pay":         "",
                "description": r["description"],
                "tags":        auto_tags,
                "posted_ts":   now_fn(),
            }
            try:
                db_insert_fn("jobs", job)
                new_jobs.append(job)
                rss_added += 1
            except Exception as e:
                logger.warning(f"Insert job failed: {e}")

    logger.info(f"jobs_automation: {rss_added} new jobs from RSS, {len(new_jobs)} total added")
    return new_jobs


# Link status labels — recheck a rotating slice every run
STATUS_TAGS = {
    "Status: Active",
    "Status: Archived by admin",
    "Status: Possibly filled",
    "Status: Expired link",
}

def recheck_existing_jobs(db_all_fn, db_update_fn, logger, now_fn=None, batch=20):
    """
    Check a rotating slice of job links; tag as 'Status: Possibly filled' or 'Status: Expired link'
    if the page returns 404/410. Never deletes.
    """
    if requests is None:
        return 0
    jobs = db_all_fn("jobs", {"select": "id,link,tags,posted_ts"}) or []
    # Only recheck jobs not already archived/expired
    recheckable = [j for j in jobs
                   if not any(t in (j.get("tags") or "") for t in
                              ("Status: Archived by admin", "Status: Expired link"))]
    # Rotate: pick oldest-rechecked slice
    recheckable = recheckable[:batch]
    updated = 0
    for j in recheckable:
        try:
            r = requests.head(j["link"], timeout=8, allow_redirects=True,
                              headers={"User-Agent": "SkillsAcademy/1.0"})
            if r.status_code in (404, 410, 403):
                old_tags = (j.get("tags") or "").replace("Status: Active", "").replace("Status: Possibly filled", "").strip(",")
                new_tags = f"{old_tags},Status: Expired link".strip(",")
                db_update_fn("jobs", {"id": j["id"]}, {"tags": new_tags})
                updated += 1
        except Exception:
            pass  # network error — skip silently
    return updated
