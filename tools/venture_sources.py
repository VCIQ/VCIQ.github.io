"""Bounded public-list reader. No login, external model, or writes to the shared feed."""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Semaphore
from urllib.parse import urlsplit

from . import venture_calls, venture_official, venture_wechat

FLASH = "https://www.chinaventure.com.cn/flash/list.html"
RSS_POOL = Semaphore(2)


def _flash(name, fetch):
    page = fetch(FLASH)
    rows = []
    pattern = (r'<h1>\s*<a\b[^>]*\shref="(/flash/(20\d{6})-\d+\.html)"[^>]*>'
               r'([^<>]{5,150})</a>\s*</h1>\s*<p>([^<>]{0,800})')
    for match in re.finditer(pattern, page):
        title = html.unescape(match[3]).strip()
        if not re.search(r'完成.{0,25}融资|获.{1,35}(?:融资|投资)|领投|跟投|参投', title):
            continue
        if re.search(r'拟|融资租赁|融资融券|债券|再融资|辟谣|否认|被曝|传闻|据传|计划|周报', title):
            continue
        try:
            date = datetime.strptime(match[2], "%Y%m%d").date().isoformat()
        except ValueError:
            continue
        # Use the dated permalink, never a relative "yesterday" label.
        rows.append(dict(publisher=name, kind="media", title=title, date=date,
                         url="https://www.chinaventure.com.cn" + match[1]))
    return rows[:20]


def fetcher(root):
    hosts = {urlsplit(root).netloc}
    if root == venture_calls.SOURCES["投资界"]:
        hosts.add("news.pedaily.cn")

    def fetch(url):
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in hosts or parts.fragment:
            raise ValueError("Unexpected source domain")
        # Do not follow arbitrary redirects or use the runner's curl config.
        result = subprocess.run([
            "curl", "-q", "--proto", "=https", "--connect-timeout", "4", "--max-time", "10",
            "--max-filesize", "2000000", "--globoff", "-fsS", "-A", "VCIQ/1.0 (+https://vciq.github.io/)",
            "-w", "\n%{http_code}", "--", url,
        ], capture_output=True, timeout=14, check=False)
        body, _, status = result.stdout.rpartition(b"\n")
        if result.returncode or status != b"200" or not body or len(body) > 2_000_000:
            raise OSError("Public list unavailable")
        return body.decode("utf-8-sig")
    return fetch


def _read(job):
    kind, name, url, collect = job
    try:
        if kind == "wechat":
            with RSS_POOL:
                rows = collect(name, fetcher(url))
        else:
            rows = collect(name, fetcher(url))
        return rows, dict(channel=kind, publisher=name, count=len(rows), ok=True)
    except Exception as exc:
        # Partial outages must not erase the previous day's articles or calls.
        print(f"{kind}/{name}: {type(exc).__name__}", file=sys.stderr)
        return [], dict(channel=kind, publisher=name, count=0, ok=False)


def scan():
    jobs = [(kind, name, root, module.collect) for kind, module in (
        ("official", venture_official), ("wechat", venture_wechat), ("call", venture_calls)
    ) for name, root in module.SOURCES.items()]
    jobs.append(("media", "投中网", FLASH, _flash))
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(_read, jobs))
    today = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    return dict(checked=today, sources=[s for _, s in results],
                items=[row for rows, _ in results for row in rows if row["date"] <= today])


if __name__ == "__main__":
    payload = scan()
    print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
