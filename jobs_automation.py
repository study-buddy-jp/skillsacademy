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
    """Manually reviewed opportunities with source, location and eligibility labels."""
    return [
        dict(
            title="Multilingual Audio Quality Rater — Fuzu Atlas",
            description=(
                "Remote freelance audio-quality rating project listed on Fuzu for Kenya. "
                "Applicants need English plus at least one of German, French, Arabic or Spanish, "
                "a computer, reliable internet and suitable audio equipment. The listing includes "
                "a short unpaid qualification task. Pay and payout method are not stated in the "
                "listing; confirm both with Fuzu before accepting work. Deadline: 21 November 2026. "
                "Review the original listing for full requirements and eligibility."
            ),
            link="https://www.fuzu.com/kenya/jobs/multilingual-audio-quality-raters-freelance-fuzu-atlas",
            platform="Fuzu Atlas",
            tags=(
                "Freelance, Remote, Kenya, AI Jobs, Audio Quality, "
                "Languages: English + German/French/Arabic/Spanish, "
                "Age eligibility: 18+ per platform terms, Deadline: 21 Nov 2026"
            ),
            pay="Not disclosed",
        ),
        dict(
            title="Photo Collection Contributor — Fuzu Atlas",
            description=(
                "Remote photo-collection contribution project listed on Fuzu for Kenya. "
                "Requires a smartphone and submission of 24 personal photos; payment depends "
                "on accepted submissions, with at least 11 photos required for payment. "
                "The listing advertises up to approximately KSh 900. Confirm the current "
                "submission rules and payout method on the original listing. "
                "Deadline: 24 November 2026."
            ),
            link="https://www.fuzu.com/kenya/jobs/photo-collection-contributor-paid-ai-project-fuzu-atlas",
            platform="Fuzu Atlas",
            tags=(
                "Freelance, Remote, Kenya, AI Jobs, Photo Collection, "
                "Smartphone Required, Age eligibility: 18+ per platform terms, "
                "Deadline: 24 Nov 2026"
            ),
            pay="Up to approx. KSh 900; acceptance-based",
        ),
        dict(
            title="Computer Activity Data Contributor — Loggy3 (18+)",
            description=(
                "Loggy3 is a computer-activity data contribution platform. Its official page "
                "states that participation is limited to people over 18 in Kenya, the "
                "Philippines, India and Pakistan. It supports Windows 10/11 and macOS. "
                "The app records screen activity, computer inputs and metadata; review its "
                "privacy notice carefully before deciding whether to participate. "
                "Earnings vary by activity and tier and are not guaranteed."
            ),
            link="https://loggy3.com/",
            platform="Loggy3 (official platform listing)",
            tags=(
                "Freelance, AI Jobs, Data Contribution, Remote, 18+ ONLY, "
                "Eligible countries: Kenya; Philippines; India; Pakistan, "
                "Age eligibility: Over 18 required"
            ),
            pay="Variable; not guaranteed",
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
            label = f"Status: Link returned {code} - review closure"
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
                tags = re.sub(r",?\s*Status: [^,]+", "", row.get("tags") or "").strip(" ,")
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
