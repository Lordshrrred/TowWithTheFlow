"""
A paid draft is written to disk the moment it arrives, before any check or build can fail.
review_queue/ leaves the runner encrypted and is copied to the owner's Mac; it is never committed.
The ledger holds only token counts and estimated cost.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent
DRAFTS = ROOT / "review_queue"
LEDGER = ROOT / "scripts" / "api_costs.jsonl"
# Published list prices, USD per million input / output tokens. An estimate, not an invoice.
RATES = {"claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}


def estimate(model: str, usage) -> float:
    rate_in, rate_out = RATES.get(model, RATES["claude-sonnet-5-5"])
    tokens_in = sum(getattr(usage, k, 0) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    return (tokens_in * rate_in + (getattr(usage, "output_tokens", 0) or 0) * rate_out) / 1_000_000


def record_cost(purpose: str, message, keyword: str = "", guarded: bool = False) -> float:
    cost = estimate(message.model, message.usage)
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": date.today().isoformat(), "purpose": purpose, "model": message.model,
                            "input": message.usage.input_tokens, "output": message.usage.output_tokens,
                            "estimated_usd": round(cost, 5), "keyword": keyword, **({"guarded": True} if guarded else {})}) + "\n")
    return cost


def month_rows(today: str | None = None) -> list[dict]:
    month = (today or date.today().isoformat())[:7]
    if not LEDGER.exists():
        return []
    rows = (json.loads(line) for line in LEDGER.read_text(encoding="utf-8").splitlines() if line.strip())
    return [r for r in rows if r["date"].startswith(month)]


def month_spend(today: str | None = None) -> float:
    return sum(r["estimated_usd"] for r in month_rows(today))


def draft_path(keyword: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", keyword.lower()).strip("-")[:60]
    return DRAFTS / f"{date.today().isoformat()}-{slug}.json"


def save(keyword: str, **fields) -> Path:
    """Create or update the draft record. Written whole, then swapped in, so a crash cannot truncate it."""
    DRAFTS.mkdir(exist_ok=True)
    path = draft_path(keyword)
    record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"keyword": keyword, "date": date.today().isoformat()}
    record.update(fields)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(record, indent=1), encoding="utf-8")
    temp.replace(path)
    return path
