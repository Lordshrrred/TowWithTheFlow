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

ROOT = Path(__file__).parent.parent
RESERVE = ROOT / "data" / "reserve"
SLUG = ROOT / "scripts" / "last_general_slug.txt"


def consume(key: str, run=subprocess.run) -> bool:
    policy = json.loads((ROOT / "data" / "publishing.json").read_text(encoding="utf-8")).get("provider_policy", "api_only")
    if not key or policy not in ("subscription_preferred", "subscription_only"):
        return False
    with tempfile.TemporaryDirectory() as temp:
        key_file = Path(temp) / "reserve.key"
        key_file.write_text(key, encoding="utf-8")
        key_file.chmod(0o600)
        for item in sorted(RESERVE.glob("*.cms")):
            draft = Path(temp) / "draft.json"
            run(["openssl", "cms", "-decrypt", "-binary", "-inform", "DER", "-in", str(item), "-inkey", str(key_file), "-out", str(draft)], check=True)
            SLUG.write_text("", encoding="utf-8")
            run([sys.executable, str(ROOT / "scripts" / "generate_post.py"), "--from-draft", str(draft)], check=True)
            if SLUG.read_text(encoding="utf-8").strip():
                item.unlink()
                return True
            item.rename(item.with_suffix(".held"))  # failed today's checks; kept for the owner to look at
    return False


if __name__ == "__main__":
    published = consume(os.environ.get("RESERVE_KEY", "").strip())
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"published={'true' if published else 'false'}\n")
    print("Published a prepared article" if published else "No prepared article used")
