"""
Publish one prepared article from the encrypted reserve, if there is one. Calls no model.
Inert until the repository has a RESERVE_KEY secret (the private key for scripts/reserve_recipient.crt),
so nothing here can publish before the owner turns it on.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import source_first
from generate_post import POSTS_DIR, daily_limit, extract_slug, published_today

ROOT = Path(__file__).parent.parent
RESERVE = ROOT / "reserve"
SLUG = ROOT / "scripts" / "last_general_slug.txt"


def consume(key: str, run=subprocess.run, retrieve=source_first.retrieve) -> bool:
    """Publish the first usable item. An item is only set aside for a fault of its own; anything temporary keeps it."""
    policy = json.loads((ROOT / "data" / "publishing.json").read_text(encoding="utf-8")).get("provider_policy", "api_only")
    if policy not in ("subscription_preferred", "subscription_only"):
        return False
    if not key:
        if any(RESERVE.glob("*.cms")):
            print("::warning::Prepared articles are waiting but RESERVE_KEY is not set")
        return False
    if published_today() >= daily_limit():
        return False
    with tempfile.TemporaryDirectory() as temp:
        key_file = Path(temp) / "reserve.key"
        key_file.write_text(key + "\n", encoding="utf-8")
        key_file.chmod(0o600)
        for item in sorted(RESERVE.glob("*.cms")):
            draft = Path(temp) / "draft.json"
            try:
                run(["openssl", "cms", "-decrypt", "-binary", "-inform", "DER", "-in", str(item), "-inkey", str(key_file), "-out", str(draft)], check=True)
                saved = json.loads(draft.read_text(encoding="utf-8"))
                content, evidence = source_first.split_evidence(saved["raw"])
            except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as error:
                print(f"::warning::Could not open reserve item {item.name}; kept ({type(error).__name__})")
                continue
            if (POSTS_DIR / f"{extract_slug(content, saved['keyword'])}.md").exists():
                item.unlink()  # already on the site: consumed once, never twice
                continue
            pages = retrieve(saved["sources"])
            if len(pages) < len(saved["sources"]):
                print(f"::warning::A source is unavailable today; {item.name} kept for a later run")
                continue
            if saved.get("status") != "verified" or source_first.problems(content, evidence, pages):
                item.rename(item.with_suffix(".held"))  # its own fault; kept for the owner to look at
                continue
            SLUG.write_text("", encoding="utf-8")
            try:
                run([sys.executable, str(ROOT / "scripts" / "generate_post.py"), "--from-draft", str(draft)], check=True)
            except subprocess.CalledProcessError:
                print(f"::warning::Publishing {item.name} failed; kept for a later run")
                continue
            if SLUG.read_text(encoding="utf-8").strip():
                item.unlink()
                return True
    return False


if __name__ == "__main__":
    published = consume(os.environ.get("RESERVE_KEY", "").strip())
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"published={'true' if published else 'false'}\n")
    print("Published a prepared article" if published else "No prepared article used")
