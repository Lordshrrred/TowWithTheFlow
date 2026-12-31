"""Shared helpers for calling the Claude API from the syndication/generation scripts.

Centralizes the retry/backoff policy so every call site behaves the same way
under rate limits or transient API errors, and logs when it's retrying so a
runaway loop is visible instead of silently burning API spend.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import anthropic

import drafts
import spend_guard

MAX_RETRIES = 3
BACKOFF_BASE_SECONDS = 2


def prepare_message(kwargs):
    kwargs = dict(kwargs)
    model = kwargs.get("model", "")
    if model in {"claude-haiku-5-5", "claude-sonnet-5-5"}:
        for name in ("temperature", "top_p", "top_k"):
            kwargs.pop(name, None)
        extra = dict(kwargs.get("extra_body") or {})
        tools = bool(kwargs.get("tools"))
        extra.setdefault("thinking", {"type": "adaptive" if tools else "between_tools" if "sonnet" in model else "disabled"})
        extra.setdefault("output_config", {"effort": "low" if tools else "medium"})
        kwargs["extra_body"] = extra
    return kwargs


def message_text(message):
    if getattr(message, "stop_reason", None) in {"max_tokens", "refusal", "model_context_window_exceeded"}:
        raise ValueError("Incomplete Claude response: " + message.stop_reason)
    return "\n".join(block.text for block in message.content if getattr(block, "type", "text") == "text").strip()


class BudgetExceeded(RuntimeError):
    pass


def monthly_cap() -> float:
    """A missing or unreadable setting means no paid calls: the ceiling must never silently vanish."""
    try:
        value = json.loads((drafts.ROOT / "data" / "publishing.json").read_text(encoding="utf-8"))["max_monthly_api_usd"]
        return max(0.0, float(value))
    except (OSError, ValueError, KeyError, TypeError):
        return 0.0


def check_budget() -> None:
    spent, cap = drafts.month_spend(), monthly_cap()
    if spent >= cap:
        raise BudgetExceeded(f"Monthly API cap of ${cap:.2f} reached (${spent:.2f} estimated)")


def make_client(api_key: str) -> anthropic.Anthropic:
    """The SDK's own retries are off: create_message retries, reserving money for each attempt."""
    return anthropic.Anthropic(api_key=api_key, max_retries=0)


RETRYABLE = (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError)


def guarded(request: dict, purpose: str, send):
    """Run one paid request under a reservation for its worst case. Returns (reply, ticket)."""
    if os.environ.get("SPEND_GUARD") == "off":  # offline tests only
        return send(), None
    unguarded = sum(r["estimated_usd"] for r in drafts.month_rows() if not r.get("guarded"))
    try:
        ticket = spend_guard.reserve(spend_guard.max_cost(request), monthly_cap(), unguarded, purpose)
    except spend_guard.Refused as refused:
        raise BudgetExceeded(str(refused)) from refused
    try:
        return send(), ticket
    except anthropic.APIStatusError as error:
        if error.status_code < 500:  # refused outright, so nothing was billed
            spend_guard.settle(ticket, 0.0)
        raise


def create_message(client: anthropic.Anthropic, *, log=print, purpose: str = "", keyword: str = "", **kwargs):
    """The one door for paid calls: reserved against the shared monthly cap, retried, recorded and settled."""
    check_budget()  # cheap refusal before anything else
    request = prepare_message(kwargs)
    name = purpose or Path(sys.argv[0]).stem or "unlabelled"
    for attempt in range(1, MAX_RETRIES + 2):
        try:
            message, ticket = guarded(request, name, lambda: client.messages.create(**request))
            break
        except RETRYABLE as error:
            if attempt > MAX_RETRIES:
                log(f"CLAUDE_API | giving up after {MAX_RETRIES} retries: {error}")
                raise
            log(f"CLAUDE_API | attempt {attempt} failed, retrying: {error}")
            time.sleep(BACKOFF_BASE_SECONDS ** attempt)
        except anthropic.APIStatusError as error:
            log(f"CLAUDE_API | request failed: {error.status_code} {error.message}")
            raise
    dump = getattr(getattr(message, "usage", None), "model_dump", None)
    usage = dump() if dump else {}
    log("CLAUDE_USAGE " + json.dumps({"model": message.model, "usage": usage, "stop_reason": message.stop_reason}))
    # Test doubles are not spending; only real models reach the ledger.
    if str(getattr(message, "model", "")).startswith("claude-") and getattr(message, "usage", None):
        cost = drafts.record_cost(name, message, keyword, guarded=ticket is not None)
        if ticket:
            spend_guard.settle(ticket, cost)
    return message
