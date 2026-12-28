#!/usr/bin/env python3
"""Tell Bing and other IndexNow engines that pages changed. Free, no account. The key file is public by design.

  python scripts/indexnow.py <slug> [<slug> ...]
  python scripts/indexnow.py --all        # every URL in the live sitemap
"""
import json, re, sys, urllib.request

HOST, KEY = "towwiththeflow.com", "05cc7f321b95a02ecd3b54e92ddeda6f"

if sys.argv[1:] == ["--all"]:
    with urllib.request.urlopen(f"https://{HOST}/sitemap.xml", timeout=60) as r:
        urls = re.findall(r"<loc>(.*?)</loc>", r.read().decode())
else:
    urls = [f"https://{HOST}/{slug}/" for slug in sys.argv[1:] if slug]
if not urls:
    sys.exit(0)
body = {"host": HOST, "key": KEY, "keyLocation": f"https://{HOST}/{KEY}.txt", "urlList": urls[:10000]}
req = urllib.request.Request("https://api.indexnow.org/indexnow", data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": "towwiththeflow-indexnow"})
with urllib.request.urlopen(req, timeout=60) as r:
    print(f"IndexNow accepted {len(urls)} URL(s): HTTP {r.status}")
