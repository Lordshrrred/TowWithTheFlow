"""
Source-first checks for new articles: sources are fetched before writing, and a draft only
publishes when every claim can be traced to them. A link that answers HTTP 200 proves nothing,
so each piece of evidence must quote words that are really on the page, and a second model
pass must agree the page supports the claim.
"""
from __future__ import annotations

import html
import json
import re
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent
EVIDENCE_MARK = "===EVIDENCE==="
SITE = "towwiththeflow.com"
AGENT = "towwiththeflow-source-check (+https://towwiththeflow.com)"


def matching_sources(keyword: str) -> list[dict]:
    """Sources whose listed terms appear in the keyword, as whole words."""
    kw = keyword.lower()
    listed = json.loads((ROOT / "data" / "sources.json").read_text(encoding="utf-8"))
    return [s for s in listed if any(re.search(rf"\b{re.escape(t)}s?\b", kw) for t in s["terms"])][:3]


def page_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|nav|header|footer)\b[^>]*>.*?</\1>", " ", raw)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split())


def retrieve(sources: list[dict]) -> list[dict]:
    """Fetch each source. Pages that refuse or are near empty are dropped, never worked around."""
    out = []
    for s in sources:
        try:
            req = urllib.request.Request(s["url"], headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=30) as r:
                text = page_text(r.read().decode("utf-8", "replace"))
        except Exception as e:
            print(f"Source unavailable: {s['url']} ({str(e)[:80]})")
            continue
        if len(text.split()) >= 120:
            out.append({"url": s["url"], "text": text[:12000], "retrieved": date.today().isoformat()})
    return out


def writer_instructions(sources: list[dict]) -> str:
    blocks = "\n\n".join(f"SOURCE {s['url']} (retrieved {s['retrieved']})\n{s['text']}" for s in sources)
    return (
        "\n\nSOURCES. Write only what these pages support, plus plain common-sense safety actions such as "
        "pulling over, using hazard lights and calling 911. No price, statistic, distance, time limit, law or "
        "coverage term unless a source states it. No personal experience, testing or anecdotes. Link a source "
        "where you rely on it, and link no other outside page. If the sources disagree, say so.\n"
        "If they do not cover the topic well enough, reply with only: INSUFFICIENT SOURCES\n"
        f"After the article, output a line containing {EVIDENCE_MARK} and then a JSON array with one item per "
        'important factual claim: {"claim": "...", "url": "...", "quote": "exact words copied from that source"}.\n\n'
        + blocks
    )


def split_evidence(reply: str) -> tuple[str, list[dict]]:
    body, _, tail = reply.partition(EVIDENCE_MARK)
    match = re.search(r"\[.*\]", tail, re.DOTALL)
    try:
        evidence = json.loads(match.group(0)) if match else []
    except json.JSONDecodeError:
        evidence = []
    return body.strip(), [e for e in evidence if isinstance(e, dict)]


def squash(text: str) -> str:
    text = text.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return " ".join(text.lower().split())


EXPERIENCE = re.compile(
    r"\b(I|we)('ve| have)? (tested|tried|drove|reviewed|seen|towed|fixed|used)\b|\bin (my|our) experience\b|\bour (drivers|technicians|testing)\b",
    re.IGNORECASE,
)
FIGURE = re.compile(
    r"\$\s?\d[\d,.]*|\b\d[\d,.]*\s?(?:%|percent|mph|psi|degrees|miles?|feet|minutes?|hours?|days?|months?|years?)",
    re.IGNORECASE,
)
PHONE = re.compile(r"\b(?:1[-. ])?\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b")


# Official guidance is to stay belted unless staying is unsafe, so "get out" must always say when.
GET_OUT = re.compile(r"\b(get (yourself |everyone |them )?out\b|exit (the|your|from|on)\b|leave (the|your) (car|vehicle)(?! in\b)|(move|walk) (well )?away from (the|your) (car|vehicle)|do not (wait|stay|sit) (in|inside))", re.IGNORECASE)
CONDITION = re.compile(r"\b(if|unless|when|only|once|before you|whether|never leave|do not leave|should (i|you)|in that case|(do not|don't|never|not to) get out|cannot get)\b|\bon the (right |left )?shoulder,|\bin those cases\b|\?$", re.IGNORECASE)


def unsafe_advice(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?:])\s+|\n+", text) if GET_OUT.search(s) and not CONDITION.search(s)]


def problems(article: str, evidence: list[dict], sources: list[dict]) -> list[str]:
    """Checks that need no model. An empty list means the draft may go to the support review."""
    found = []
    pages = {s["url"]: squash(s["text"]) for s in sources}
    body = re.sub(r"^---\n.*?\n---\n?", "", article, flags=re.DOTALL)
    for url in re.findall(r"https?://[^\s)\"'>\]]+", article):
        url = url.rstrip(".,")
        if SITE not in url and url not in pages:
            found.append(f"Link to a page that was not retrieved: {url}")
    everything = " ".join(pages.values())
    for figure in FIGURE.findall(body):
        if squash(figure) not in everything:
            found.append(f"Figure not stated by any source: {figure}")
    if EXPERIENCE.search(body):
        found.append("Claims personal experience or testing")
    if PHONE.search(body):
        found.append("Contains a phone number")
    for sentence in unsafe_advice(body):
        found.append(f"Says to leave the car without saying when: {sentence.strip()[:90]}")
    if not evidence:
        found.append("No evidence was supplied")
    for e in evidence:
        page = pages.get(str(e.get("url", "")))
        quote = squash(str(e.get("quote", "")))
        if page is None or len(quote) < 20 or quote not in page:
            found.append(f"Quote is not on the cited page: {str(e.get('claim', ''))[:90]}")
    return found


REVIEW_PROMPT = (
    "You check a roadside-help article against its sources before it is published. List every factual claim "
    "(prices, laws, insurance terms, safety instructions, causes of faults) that the sources do not support, and "
    "any place the article or sources contradict each other. Advice on staying in or leaving a vehicle needs a "
    "source and the same conditions the source gives. Ignore plain common-sense actions such as pulling "
    'over, hazard lights and calling 911. Reply with JSON only: {"unsupported": [], "contradictions": []}'
)


def parse_review(reply: str) -> list[str]:
    match = re.search(r"\{.*\}", reply, re.DOTALL)
    try:
        data = json.loads(match.group(0))
        return [f"Unsupported: {c}" for c in data["unsupported"]] + [f"Contradiction: {c}" for c in data["contradictions"]]
    except (AttributeError, KeyError, TypeError, json.JSONDecodeError):
        return ["Support review gave no readable answer"]
