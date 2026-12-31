"""One shared, atomic record of paid API money, so workflows running at once cannot pass the monthly cap.

Before a paid call the worst it could cost is reserved in a ledger kept on its own Git ref. A push is accepted
only if nobody else changed the ledger meanwhile, so two runners can never both take the last cents. After the
call the reservation is settled to the real cost. If the outcome is unknown (crash, timeout) it stays at the
worst case. Anything that goes wrong here means no paid call.
"""

from __future__ import annotations

import json
import os
import subprocess
import uuid
from datetime import date
from pathlib import Path

REF = "refs/spend/ledger"
ROOT = Path(__file__).resolve().parent.parent
ATTEMPTS = 8
# Published list prices, USD per million input / output tokens.
RATES = {"claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.1, 0.5)}
# Web search puts its results into the input, which cannot be measured beforehand.
TOOL_TOKENS, TOOL_FEES = 200_000, 0.10


class Refused(RuntimeError):
    pass


def max_cost(request: dict) -> float:
    """A token is at least one byte, so the request's size in bytes is an upper bound on its tokens."""
    rate_in, rate_out = RATES.get(request.get("model", ""), RATES["claude-sonnet-5-5"])
    tokens = len(json.dumps(request, default=str).encode("utf-8")) + 1_000
    extra = TOOL_FEES if request.get("tools") else 0.0
    if request.get("tools"):
        tokens += TOOL_TOKENS
    # 1.25: writing to the prompt cache costs a quarter more than plain input.
    return (tokens * rate_in * 1.25 + int(request.get("max_tokens", 0)) * rate_out) / 1_000_000 + extra


def _git(*args: str, data: str | None = None) -> str:
    who = {"GIT_AUTHOR_NAME": "spend-guard", "GIT_AUTHOR_EMAIL": "spend-guard@localhost",
           "GIT_COMMITTER_NAME": "spend-guard", "GIT_COMMITTER_EMAIL": "spend-guard@localhost"}
    done = subprocess.run(["git", "-C", str(ROOT), *args], input=data, capture_output=True, text=True,
                          timeout=60, env={**os.environ, **who})
    if done.returncode:
        raise Refused(f"spend ledger: git {args[0]} failed")
    return done.stdout.strip()


def _remote() -> str:
    return os.environ.get("SPEND_REMOTE") or "origin"


def _read() -> tuple[str | None, list[dict]]:
    if not _git("ls-remote", _remote(), REF):
        return None, []
    _git("fetch", "-q", "--no-tags", _remote(), REF)
    tip = _git("rev-parse", "FETCH_HEAD")
    return tip, [json.loads(line) for line in _git("show", f"{tip}:ledger.jsonl").splitlines() if line.strip()]


def _write(tip: str | None, rows: list[dict], message: str) -> None:
    blob = _git("hash-object", "-w", "--stdin", data="".join(json.dumps(r) + "\n" for r in rows))
    tree = _git("mktree", data=f"100644 blob {blob}\tledger.jsonl\n")
    commit = _git("commit-tree", tree, *(["-p", tip] if tip else []), "-m", message)
    _git("push", "-q", _remote(), f"{commit}:{REF}")


def _change(edit, message: str):
    """Read, edit, push; someone else pushing first means read again."""
    for _ in range(ATTEMPTS):
        tip, rows = _read()
        result = edit(rows)
        try:
            _write(tip, rows, message)
            return result
        except Refused:
            continue
    raise Refused("spend ledger is busy or cannot be written")


def total(rows: list[dict], month: str) -> float:
    return sum(r["max"] if r.get("actual") is None else r["actual"] for r in rows if r["month"] == month)


def reserve(amount: float, cap: float, unguarded: float, purpose: str, month: str | None = None) -> str:
    """Take `amount` out of this month's allowance, or raise. `unguarded` is spend recorded outside this ledger."""
    month = month or date.today().isoformat()[:7]
    ticket = uuid.uuid4().hex

    def edit(rows):
        used = total(rows, month) + unguarded
        if used + amount > cap:
            raise Refused(f"Monthly API cap of ${cap:.2f} would be passed (${used:.3f} used or reserved, up to ${amount:.3f} more)")
        rows.append({"id": ticket, "month": month, "purpose": purpose, "max": round(amount, 5), "actual": None})
        return ticket

    return _change(edit, "reserve")


def settle(ticket: str, actual: float) -> None:
    """Replace a reservation with what was really spent. Failure leaves the worst case counted."""
    def edit(rows):
        for r in rows:
            if r["id"] == ticket:
                r["actual"] = round(actual, 5)

    try:
        _change(edit, "settle")
    except Refused:
        pass
