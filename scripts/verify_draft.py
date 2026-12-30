"""
The same checks the publisher applies, for a draft written elsewhere (the owner's subscription writers).
  python scripts/verify_draft.py brief            -> {"keyword", "prompt", "sources"} or {"keyword": null, "reason"}
  python scripts/verify_draft.py check DRAFT.json -> {"problems": [...]}  (re-fetches the sources)
No model is called and nothing is published.
"""
import json
import re
import sys
from pathlib import Path

import source_first
from generate_post import SYSTEM_PROMPT, load_post_index, overlapping_title, pick_keyword


def brief(skip_keywords: list[str]) -> dict:
    index = load_post_index() + [("", k) for k in skip_keywords]  # topics already in the bank count as covered
    keyword, sources, reason = pick_keyword(index)
    if not keyword:
        return {"keyword": None, "reason": reason}
    prompt = (f'{SYSTEM_PROMPT}\n\nWrite a complete Hugo markdown post for the keyword: "{keyword}"'
              f"{source_first.writer_instructions(sources)}")
    return {"keyword": keyword, "prompt": prompt, "sources": [{"url": s["url"], "retrieved": s["retrieved"]} for s in sources]}


def check(path: str) -> dict:
    draft = json.loads(Path(path).read_text(encoding="utf-8"))
    content, evidence = source_first.split_evidence(draft["raw"])
    found = source_first.problems(content, evidence, source_first.retrieve(draft["sources"]))
    for field in ("title", "description", "slug", "date"):
        if not re.search(rf"^{field}:", content, re.MULTILINE):
            found.append(f"No {field} in the frontmatter")
    words = len(re.sub(r"^---\n.*?\n---\n?", "", content, flags=re.DOTALL).split())
    if words < 400:
        found.append(f"Too thin: {words} words")
    title = re.search(r'^title:\s*["\']?(.+?)["\']?\s*$', content, re.MULTILINE)
    clash = title and overlapping_title(title.group(1), load_post_index())
    if clash:
        found.append(f"Competes with /{clash}/")
    return {"problems": found}


if __name__ == "__main__":
    command, *rest = sys.argv[1:]
    print(json.dumps(brief(json.loads(rest[0]) if rest else []) if command == "brief" else check(rest[0])))
