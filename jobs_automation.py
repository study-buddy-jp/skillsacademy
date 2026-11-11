"""Remote vacancy discovery. Uses public sources and the existing jobs-table schema."""
import html
import re
import xml.etree.ElementTree as ET
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import requests

HEADERS={"User-Agent":"SkillsAcademy-RemoteJobs/2.0"}
TIMEOUT=10
RECHECK_TIMEOUT=5
RECHECK_LIMIT=20
TRACKING_PARAMS={"fbclid","gclid","mc_cid","mc_eid","ref","source","ref_src"}
REMOTE=re.compile(r"\b(remote|distributed|work from anywhere|anywhere in the world|home[- ]based)\b",re.I)
ONSITE=re.compile(r"\b(on[- ]site|onsite|in[- ]person|office[- ]based|must relocate)\b",re.I)
TAGS=re.compile(r"<[^>]+>")
RSS=(
 ("We Work Remotely","https://weworkremotely.com/remote-jobs.rss","Remote"),
 ("Remote.co","https://remote.co/remote-jobs/feed/","Remote"),
 ("Upwork","https://www.upwork.com/ab/feed/jobs/rss?q=remote&sort=recency","Remote, Freelance"),
 ("Freelancer","https://www.freelancer.com/rss/jobs.xml","Remote, Freelance"),
)
APIS=(
 ("Remotive","https://remotive.com/api/remote-jobs?limit=100"),
 ("RemoteOK","https://remoteok.com/api"),
 ("Arbeitnow","https://www.arbeitnow.com/api/job-board-api"),
)

def clean(value, limit=600):
    return re.sub(r"\s+"," ",TAGS.sub(" ",html.unescape(str(value or "")))).strip()[:limit]

def canonical(url):
    """Normalize tracking noise while preserving query parameters that may identify a vacancy."""
    try:
        p=urlsplit(str(url or "").strip())
        if p.scheme not in ("http","https") or not p.netloc or p.username or p.password:return ""
        host=p.hostname.lower() if p.hostname else ""
        if not host:return ""
        if p.port and not ((p.scheme=="http" and p.port==80) or (p.scheme=="https" and p.port==443)):
            host=f"{host}:{p.port}"
        query=[]
        for key,value in parse_qsl(p.query,keep_blank_values=True):
            low=key.lower()
            if low.startswith("utm_") or low in TRACKING_PARAMS:continue
            query.append((key,value))
        query.sort()
        return urlunsplit(("https",host,p.path.rstrip("/") or "/",urlencode(query,doseq=True),""))
    except Exception:return ""

def remote(title,desc,location=""):
    text=" ".join((title or "",desc or "",location or ""))
    return bool(REMOTE.search(text)) and not ONSITE.search(text)

def rss_items(content,source,tags):
    root=ET.fromstring(content); ns="{http://www.w3.org/2005/Atom}"
    items=root.findall(".//item") or root.findall(".//"+ns+"entry")
    out=[]
    for item in items[:40]:
        title=clean(item.findtext("title") or item.findtext(ns+"title"),150)
        desc=clean(item.findtext("description") or item.findtext("summary") or item.findtext(ns+"summary"))
        link=item.findtext("link") or ""
        if not link:
            el=item.find(ns+"link"); link=el.attrib.get("href","") if el is not None else ""
        remote_feed = source in ("We Work Remotely","Remote.co","Upwork")
        if title and canonical(link) and (remote_feed and not ONSITE.search(title+" "+desc) or remote(title,desc)):
            out.append(dict(title=title,description=desc,link=link,platform=source,tags=tags,pay=""))
    return out

def api_items(source,payload):
    if source=="Remotive": rows=payload.get("jobs",[])
    elif source=="RemoteOK": rows=[x for x in payload if isinstance(x,dict) and x.get("position")] if isinstance(payload,list) else []
    else: rows=payload.get("data",[])
    out=[]
    for x in rows[:40]:
        title=clean(x.get("title") or x.get("position"),150)
        desc=clean(x.get("description") or x.get("description_text") or x.get("company_name"))
        link=x.get("url") or x.get("apply_url") or x.get("job_url") or ""
        loc=clean(x.get("candidate_required_location") or x.get("location") or x.get("job_type"),120)
        remote_api = source in ("Remotive","RemoteOK")
        if title and canonical(link) and (remote_api and not ONSITE.search(title+" "+desc+" "+loc) or remote(title,desc,loc)):
            out.append(dict(title=title,description=desc,link=link,platform=source,tags="Remote",pay=clean(x.get("salary") or x.get("salary_range"),80)))
    return out

def discover_remote_jobs(db_all,db_insert,db_update,uid,now,logger):
    existing={canonical(x.get("link")):x for x in db_all("jobs",{"select":"id,link,tags"}) if canonical(x.get("link"))}
    added=0
    added_jobs=[]
    for source,url,tags in RSS:
        try:
            r=requests.get(url,headers=HEADERS,timeout=TIMEOUT)
            if r.status_code!=200: logger.warning("Feed %s returned %s",source,r.status_code); continue
            jobs=rss_items(r.content,source,tags)
            for j in jobs:
                key=canonical(j["link"])
                if key in existing: continue
                row=dict(id=uid(),title=j["title"],platform=source,link=j["link"],pay=j["pay"],description=j["description"],tags=j["tags"]+", Status: Source listed",posted_ts=now())
                db_insert("jobs",row); existing[key]=row; added_jobs.append(row); added+=1
        except Exception: logger.exception("RSS discovery failed: %s",source)
    for source,url in APIS:
        try:
            r=requests.get(url,headers=HEADERS,timeout=TIMEOUT)
            if r.status_code!=200: logger.warning("API %s returned %s",source,r.status_code); continue
            for j in api_items(source,r.json()):
                key=canonical(j["link"])
                if key in existing: continue
                row=dict(id=uid(),title=j["title"],platform=source,link=j["link"],pay=j["pay"],description=j["description"],tags=j["tags"]+", Status: Source listed",posted_ts=now())
                db_insert("jobs",row); existing[key]=row; added_jobs.append(row); added+=1
        except Exception: logger.exception("API discovery failed: %s",source)
    logger.info("Discovery added %d remote listings; retained %d existing rows",added,len(existing))
    return added_jobs

def recheck_existing_jobs(db_all,db_update,logger,now_fn=None):
    # Rotate through the full history so the same newest records are not checked forever.
    rows=db_all("jobs",{"select":"id,link,tags,posted_ts","order":"posted_ts.asc"})
    if not rows:return 0
    start=0
    if now_fn:
        start=(int(now_fn()//(6*3600))*RECHECK_LIMIT)%len(rows)
    count=min(RECHECK_LIMIT,len(rows))
    selected=rows[start:start+count] + rows[:max(0,start+count-len(rows))]
    checked=0
    for row in selected:
        if not canonical(row.get("link")):continue
        try:
            r=requests.get(row["link"],headers=HEADERS,timeout=RECHECK_TIMEOUT,allow_redirects=True,stream=True)
            code=r.status_code; r.close()
            tags=re.sub(r",?\s*Status: [^,]+","",row.get("tags") or "").strip(" ,")
            if code in (404,410): label="Status: Link returned %d - review closure"%code
            elif 200<=code<400: label="Status: Link reachable - availability not guaranteed"
            else: label="Status: Verification inconclusive"
            updated=(tags+", "+label).strip(", ")
            if updated!=(row.get("tags") or ""):db_update("jobs",{"id":row["id"]},{"tags":updated})
            checked+=1
        except Exception:logger.exception("Recheck failed for job %s",row.get("id"))
    logger.info("Rechecked %d of %d retained jobs; deleted 0",checked,len(rows))
    return checked
