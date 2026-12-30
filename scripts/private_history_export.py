#!/usr/bin/env python3
"""
Read-only export of full GA4 and Search Console history, for the private EarthStar Command dashboard.

This repository is public, so the result is encrypted to scripts/history_export_recipient.crt before it
leaves the runner. Only the holder of the matching private key can read it. Nothing is printed but counts.
"""
import hashlib, json, os, subprocess, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2 import service_account

ROOT = Path(__file__).resolve().parent
PID = os.environ["GA_PROPERTY_ID"].strip()
SITE = (os.environ.get("SEARCH_CONSOLE_SITE_URL") or os.environ.get("GSC_SITE_URL") or "").strip()
creds = service_account.Credentials.from_service_account_info(
    json.loads(os.environ["GA_CREDENTIALS_JSON"]),
    scopes=["https://www.googleapis.com/auth/analytics.readonly", "https://www.googleapis.com/auth/webmasters.readonly"])
creds.refresh(Request())
START, END = "2025-01-01", (date.today() - timedelta(days=1)).isoformat()


def call(url, body=None, tries=4):
    for attempt in range(tries):
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {creds.token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf8", "replace")[:300]
            if e.code in (429, 500, 503) and attempt < tries - 1:
                time.sleep(5 * (attempt + 1)); continue
            return {"error": e.code, "detail": detail}
        except Exception as e:
            if attempt == tries - 1:
                return {"error": "network", "detail": str(e)[:200]}
            time.sleep(3)


def ga(dims, metrics, ranges=None, where=None, limit=25000):
    body = {"dateRanges": ranges or [{"startDate": START, "endDate": END}], "dimensions": [{"name": d} for d in dims],
            "metrics": [{"name": m} for m in metrics], "limit": limit, "keepEmptyRows": False}
    if where:
        body["dimensionFilter"] = where
    d = call(f"https://analyticsdata.googleapis.com/v1beta/properties/{PID}:runReport", body)
    if "error" in d:
        return d
    names = [h["name"] for h in d.get("dimensionHeaders", [])] + [h["name"] for h in d.get("metricHeaders", [])]
    return {"rowCount": d.get("rowCount", 0), "timeZone": d.get("metadata", {}).get("timeZone"), "columns": names,
            "rows": [[x["value"] for x in r.get("dimensionValues", [])] + [x["value"] for x in r.get("metricValues", [])] for r in d.get("rows", [])]}


def eq(field, value):
    return {"filter": {"fieldName": field, "stringFilter": {"value": value}}}


def span(days, back=0):
    end = date.today() - timedelta(days=1 + back)
    return {"startDate": (end - timedelta(days=days - 1)).isoformat(), "endDate": end.isoformat()}


CORE = ["totalUsers", "newUsers", "sessions", "screenPageViews", "engagedSessions", "engagementRate", "userEngagementDuration"]
BEHAVE = ["sessions", "totalUsers", "engagedSessions", "userEngagementDuration", "screenPageViews"]
out = {"generatedAt": date.today().isoformat(), "start": START, "end": END, "ga": {}, "gsc": {}, "inspect": []}
g = out["ga"]
g["monthly"] = ga(["yearMonth"], CORE)
g["weekly"] = ga(["isoYearIsoWeek"], CORE)
g["daily"] = ga(["date"], CORE)
g["total"] = ga([], CORE + ["totalRevenue"])
g["windows"] = {f"{n}d": {"current": ga([], CORE, [span(n)]), "previous": ga([], CORE, [span(n, n)])} for n in (1, 7, 28, 90)}
g["channelsMonthly"] = ga(["yearMonth", "sessionDefaultChannelGroup"], ["sessions", "engagedSessions", "totalUsers"])
g["sources"] = ga(["sessionSource", "sessionMedium"], ["sessions", "engagedSessions", "totalUsers"])
g["sources28"] = ga(["sessionSource", "sessionMedium"], ["sessions", "engagedSessions", "totalUsers"], [span(28)])
g["sources1"] = ga(["sessionSource", "sessionMedium"], ["sessions", "engagedSessions", "totalUsers"], [span(1)])
g["events7"] = ga(["eventName"], ["eventCount", "sessions", "totalUsers"], [span(7)])
g["events90"] = ga(["eventName"], ["eventCount", "sessions", "totalUsers"], [span(90)])
g["channels28"] = {k: ga(["sessionDefaultChannelGroup"], ["sessions", "engagedSessions"], [span(28, b)]) for k, b in (("current", 0), ("previous", 28))}
g["devices"] = ga(["deviceCategory"], ["sessions", "engagedSessions"])
g["countries"] = ga(["country"], ["sessions", "engagedSessions"], limit=40)
g["cities"] = ga(["city"], ["sessions", "engagedSessions"], limit=25)
g["hosts"] = ga(["hostName"], ["sessions", "engagedSessions"])
g["browsers"] = ga(["browser", "operatingSystem", "country"], ["sessions", "engagedSessions"], limit=60)
g["countriesMonthly"] = ga(["yearMonth", "country"], ["sessions", "engagedSessions"], limit=10000)
g["newReturning"] = ga(["newVsReturning"], ["sessions", "totalUsers"])
g["landing"] = ga(["landingPage"], BEHAVE, limit=2500)
g["landing28"] = {k: ga(["landingPage"], BEHAVE, [span(28, b)], limit=2500) for k, b in (("current", 0), ("previous", 28))}
g["landingChannel"] = ga(["landingPage", "sessionDefaultChannelGroup"], ["sessions", "engagedSessions"], limit=5000)
g["pages"] = ga(["pagePath"], ["screenPageViews", "totalUsers", "userEngagementDuration", "sessions"], limit=2500)
g["events"] = ga(["eventName"], ["eventCount", "sessions", "totalUsers"])
g["events28"] = ga(["eventName"], ["eventCount", "sessions", "totalUsers"], [span(28)])
g["eventsMonthly"] = ga(["yearMonth", "eventName"], ["eventCount", "sessions"])
g["eventsByPage"] = ga(["eventName", "pagePath"], ["eventCount", "sessions"], limit=5000,
                       where={"notExpression": {"filter": {"fieldName": "eventName", "inListFilter": {"values": ["page_view", "session_start", "first_visit", "user_engagement", "scroll"]}}}})
g["outbound"] = ga(["linkDomain", "pagePath"], ["eventCount"], where=eq("eventName", "click"), limit=3000)

site = urllib.parse.quote(SITE, safe="")
def gsc(dims, days=None, back=0, limit=25000):
    r = span(days, back + 2) if days else {"startDate": START, "endDate": END}
    d = call(f"https://searchconsole.googleapis.com/webmasters/v3/sites/{site}/searchAnalytics/query",
             {**r, "dimensions": dims, "rowLimit": limit, "dataState": "final"})
    return d if "error" in d else {"rows": d.get("rows", []), **r}

s = out["gsc"]
s["site"] = SITE
s["daily"] = gsc(["date"])
s["pages"] = gsc(["page"])
s["queries"] = gsc(["query"])
s["queryPage"] = gsc(["query", "page"])
s["devices"] = gsc(["device"])
s["countries"] = gsc(["country"], limit=30)
for n in (7, 28, 90):
    s[f"total{n}"] = {"current": gsc([], n), "previous": gsc([], n, n)}
s["pages28"] = {"current": gsc(["page"], 28), "previous": gsc(["page"], 28, 28)}
s["sites"] = call("https://searchconsole.googleapis.com/webmasters/v3/sites")
s["sitemaps"] = call(f"https://searchconsole.googleapis.com/webmasters/v3/sites/{site}/sitemaps")

# Index status for the pages the live sitemap lists (URL Inspection allows 2,000 a day).
import re
def sitemap(url, seen):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "history-export"}), timeout=60) as r:
            text = r.read().decode("utf8", "replace")
    except Exception as e:
        seen["errors"].append(f"{url}: {e}"[:200]); return
    locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text)
    if "<sitemapindex" in text:
        for u in locs:
            sitemap(u, seen)
    else:
        seen["urls"].extend(locs)

seen = {"urls": [], "errors": []}
sitemap(os.environ["SITE_BASE"].rstrip("/") + "/sitemap.xml", seen)
out["sitemap"] = seen
limit = int(os.environ.get("INSPECT_LIMIT", "1500"))
def inspect(u):
    d = call("https://searchconsole.googleapis.com/v1/urlInspection/index:inspect", {"inspectionUrl": u, "siteUrl": SITE}, tries=4)
    if "error" in d:
        return {"url": u, "error": d["error"], "detail": d.get("detail", "")[:120]}
    r = d.get("inspectionResult", {}).get("indexStatusResult", {})
    return {"url": u, **{k: r.get(k) for k in ("verdict", "coverageState", "lastCrawlTime", "googleCanonical", "userCanonical", "robotsTxtState", "indexingState", "pageFetchState")}}

# A fixed, evenly spread sample of real pages, so the indexed share can be compared from day to day.
pages = sorted(u for u in seen["urls"] if "/tags/" not in u)
# The same addresses every time (scripts/index_sample.txt), so days can be compared. Removed pages are
# replaced by hash order, which new pages barely disturb.
pinned = ROOT / "index_sample.txt"
wanted = set(pinned.read_text().split()) if pinned.exists() else set()
urls = [u for u in pages if u in wanted][:limit]
urls += sorted((u for u in pages if u not in wanted), key=lambda u: hashlib.sha256(u.encode()).hexdigest())[:max(0, limit - len(urls))]
urls.sort()
# Plus a different slice each day of everything else, to discover problems the fixed sample cannot see.
rest = [u for u in pages if u not in set(urls)]
extra = int(os.environ.get("ROTATING_LIMIT", "200"))
start = (date.today().toordinal() * extra) % len(rest) if rest else 0
rotating = set((rest[start:] + rest[:start])[:extra])
stable = len(urls)
urls = urls + sorted(rotating)
if urls:
    first = inspect(urls[0])
    if "error" in first:
        out["inspect"] = [first]
    else:
        with ThreadPoolExecutor(4) as pool:
            out["inspect"] = [first, *pool.map(inspect, urls[1:])]
        for i, row in enumerate(out["inspect"]):
            row["sample"] = "stable" if i < stable else "rotating"

plain = ROOT / "_history.json"
plain.write_text(json.dumps(out))
try:
    subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", "-in", str(plain),
                    "-out", os.environ.get("OUT", "history.cms"), str(ROOT / "history_export_recipient.crt")], check=True)
finally:
    plain.unlink()
bad = [k for k, v in g.items() if isinstance(v, dict) and "error" in v] + [k for k, v in s.items() if isinstance(v, dict) and "error" in v]
print(f"ga reports={len(g)} gsc reports={len(s)} sitemap urls={len(seen['urls'])} inspected={len(out['inspect'])} failed={bad}")
