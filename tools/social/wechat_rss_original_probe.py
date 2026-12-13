"""Explicit, non-replayable original-page checks for private RSS candidates.

Preview is read-only. Live checks share the existing request ledger and stop
lock, leave RSS observations untouched, and never follow a redirect. A match
attests only to independently read page metadata, never to an article's claims.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
from datetime import UTC, date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit, urlunsplit
from uuid import NAMESPACE_URL, uuid5

from .adapters.wechat import identity
from .adapters.wechat_transport import FetchError, PublicTransport, checked_url
from .batch import ROOT, MAX_LINE, decode, private_root, read_private, write_private
from .contracts import ContractError, assert_safe, digest, validate
from .guard import GuardError, assert_unchanged, output_path, protected_snapshot, runtime_paths
from .scheduler import instant, utc
from .scheduler_state import SchedulerStore, read_state
from .shadow_state import STOP_FILE, load, run_prefix, save, stopped, stopped_run_lock, require_stop_owner
from tools.wechat_link_policy import classify_wechat_article_url

VERSION = "wechat-rss-original-probe-v1"
MAX_SAMPLES = 8
CHINA = timezone(timedelta(hours=8))
PAUSES = {"auth_required": "auth", "verification_required": "verification", "rate_limited": "rate_limit"}
UNSAFE = {"UNSAFE_DESTINATION", "CROSS_PROVIDER_REDIRECT", "REDIRECT_LIMIT", "NON_PUBLIC_DESTINATION"}


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _clean(value):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", html.unescape(value))).strip()


def _code(exc):
    value = getattr(exc, "code", "ORIGINAL_PROBE_ERROR")
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,119}", value) else "ORIGINAL_PROBE_ERROR"


def _private_input(root, path, roots):
    try:
        relative = Path(path).relative_to(root).as_posix()
    except ValueError:
        raise GuardError("original_probe_input_outside_state") from None
    if output_path(root, relative, repo_roots=roots) != Path(path):
        raise GuardError("original_probe_input_outside_state")
    return read_private(root, relative, roots, maximum=MAX_LINE)


def _private_directory(root, relative, roots):
    # parents=True applies mode only to the leaf. Check/create each level;
    # existing permissive directories are rejected, never silently chmoded.
    output_path(root, relative + "/.path-check", repo_roots=roots)
    directory = root
    for part in relative.split("/"):
        directory = directory / part
        directory.mkdir(mode=0o700, exist_ok=True)
        if not directory.is_dir() or os.name == "posix" and directory.stat().st_mode & 0o077:
            raise GuardError("original_probe_private_directory_permissions")


def prepare_samples(document):
    """Return sanitized metadata and separate in-memory targets; never edit input."""
    if not isinstance(document, list) or not 1 <= len(document) <= MAX_SAMPLES:
        raise ContractError("original_probe_sample_count")
    prepared, seen = [], set()
    for row in document:
        if (not isinstance(row, dict) or row.get("originalVerified") is not False
                or row.get("factVerified") is not False):
            raise ContractError("original_probe_candidate_verification")
        candidate_id, source_id = row.get("id"), row.get("sourceId")
        title, names, biz = row.get("title"), row.get("expectedAccountNames"), row.get("observedBiz")
        if (not isinstance(candidate_id, str) or not re.fullmatch(r"[a-f0-9]{24,64}", candidate_id)
                or not isinstance(source_id, str) or not re.fullmatch(r"wechat-rss-[a-z0-9-]{1,80}", source_id)
                or not isinstance(title, str) or not 1 <= len(title) <= 260
                or not isinstance(names, list) or not 1 <= len(names) <= 4
                or not all(isinstance(n, str) and 1 <= len(n) <= 120 and _clean(n) for n in names)
                or not isinstance(biz, str) or not re.fullmatch(r"[A-Za-z0-9+/=]{4,100}", biz)):
            raise ContractError("original_probe_sample_shape")
        try:
            published = instant(row["publishedAt"])
        except (KeyError, TypeError, ValueError):
            raise ContractError("original_probe_sample_date") from None
        raw = row.get("url")
        if not isinstance(raw, str) or not 1 <= len(raw) <= 4096 or re.search(r"[\s\\\x00-\x1f]", raw):
            raise ContractError("original_probe_url")
        try:
            parts = urlsplit(raw)
            if (parts.scheme not in {"http", "https"} or parts.hostname != "mp.weixin.qq.com"
                    or parts.username is not None or parts.password is not None or parts.port is not None
                    or parts.fragment not in {"", "rd"}):
                raise ValueError
            target = urlunsplit(("https", parts.netloc, parts.path, parts.query, ""))
            checked_url(target)
            if classify_wechat_article_url(target) != "durable":
                raise ValueError
            _, canonical = identity(target)
            query_biz = [v for k, v in parse_qsl(parts.query) if k == "__biz"]
            if query_biz and query_biz != [biz]:
                raise ValueError
        except (ValueError, FetchError):
            raise ContractError("original_probe_url") from None
        if canonical in seen:
            raise ContractError("original_probe_duplicate_target")
        seen.add(canonical)
        normalizations = []
        if parts.scheme == "http":
            normalizations.append("independent-https-target")
        if parts.fragment:
            normalizations.append("fragment-omitted-from-probe-target")
        public = {"candidateId": candidate_id, "sourceId": source_id, "expectedTitle": title,
                  "expectedAccountNames": names[:], "expectedPublishedAt": utc(published),
                  "expectedBiz": biz, "canonicalUrl": canonical,
                  "inputUrlSha256": _sha(raw.encode()), "probeTargetSha256": _sha(target.encode()),
                  "inputScheme": parts.scheme, "probeTargetDerivation": normalizations,
                  "candidateUnchanged": True, "originalVerified": False, "factVerified": False}
        assert_safe(public)
        prepared.append((public, target))
    return prepared


class _Metadata(HTMLParser):
    """Capture only original-page fields; no URL-derived or RSS fallbacks."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values = {}
        self.stack = []
        self.scripts = []
        self.content_chars = 0
        self.has_content = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        capture = {"activity-name": "title", "js_name": "account", "publish_time": "date",
                   "js_content": "content"}.get(attrs.get("id"))
        if capture == "content":
            self.has_content = True
        if tag == "meta":
            name = (attrs.get("property") or attrs.get("name") or "").casefold()
            if name in {"og:title", "article:published_time", "date", "datepublished"}:
                self.values.setdefault(name, []).append(attrs.get("content") or "")
        if tag not in {"meta", "br", "img", "input", "link", "hr", "wbr", "source", "area", "base", "embed", "param"}:
            self.stack.append((tag, capture))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if any(tag == "script" for tag, _ in self.stack):
            self.scripts.append(data)
            return
        if any(tag == "style" for tag, _ in self.stack):
            return
        for kind in {capture for _, capture in self.stack if capture}:
            if kind == "content":
                self.content_chars += len(data.strip())
            else:
                self.values.setdefault(kind, []).append(data)


def _script_values(scripts, names):
    result = []
    for body in scripts:
        for name in names:
            pattern = (r"(?<![\w$])" + re.escape(name)
                       + r"""\s*=\s*(?:"((?:\\.|[^"\\])*)"|'((?:\\.|[^'\\])*)'|(\d{10,13})(?!\d))""")
            for match in re.finditer(pattern, body):
                value = next(group for group in match.groups() if group is not None)
                value = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), value)
                value = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m[1], 16)), value)
                value = value.replace("\\/", "/").replace("\\'", "'").replace('\\"', '"')
                result.append(_clean(value))
    return result


def _one(values):
    choices = {_clean(value) for value in values if _clean(value)}
    return next(iter(choices)) if len(choices) == 1 else None


def _page_date(value):
    value = _clean(value)
    try:
        if re.fullmatch(r"\d{10}(?:\d{3})?", value):
            stamp = int(value) / (1000 if len(value) == 13 else 1)
            parsed = datetime.fromtimestamp(stamp, UTC)
            return utc(parsed), parsed.astimezone(CHINA).date().isoformat()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value).isoformat(), value
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=CHINA)
        return utc(parsed), parsed.astimezone(CHINA).date().isoformat()
    except (ValueError, OverflowError, OSError):
        return None


def inspect_original(body, expected, observed_at):
    if any(text in body for text in ("该内容已被发布者删除", "此内容因违规无法查看")):
        raise FetchError("network_error", "ORIGINAL_UNAVAILABLE")
    if "访问过于频繁" in body:
        raise FetchError("rate_limited", "ORIGINAL_RATE_LIMIT", retry_after=300)
    if (any(text in body for text in ("环境异常", "当前环境存在异常", "请在微信客户端打开链接", "请输入验证码",
                                      "正常行为不是自动程序"))
            or re.search(r"antispider|VerifyCode|captcha[_-]container", body, re.I)):
        raise FetchError("verification_required", "ORIGINAL_VERIFICATION_REQUIRED")
    if re.search(r'<(?:form|input)[^>]+(?:login|password)', body, re.I):
        raise FetchError("auth_required", "ORIGINAL_LOGIN_PAGE")
    parser = _Metadata()
    parser.feed(body)
    titles = parser.values.get("og:title", []) + _script_values(parser.scripts, ("msg_title",))
    if parser.values.get("title"):
        titles.append("".join(parser.values["title"]))
    accounts = _script_values(parser.scripts, ("nickname", "profile_nickname", "account_name"))
    if parser.values.get("account"):
        accounts.append("".join(parser.values["account"]))
    title, account = _one(titles), _one(accounts)
    # __biz in a requested URL is never accepted as page evidence.
    page_biz = _one(_script_values(parser.scripts, ("biz", "__biz")))
    dates = []
    for name in ("article:published_time", "date", "datepublished"):
        dates.extend(parser.values.get(name, []))
    if parser.values.get("date"):
        dates.append("".join(parser.values["date"]))
    dates.extend(_script_values(parser.scripts, ("oriCreateTime", "createTime", "ct", "publish_time", "publishTime")))
    parsed_dates = [parsed for value in dates if (parsed := _page_date(value))]
    day = _one([value[1] for value in parsed_dates])
    published = next((value[0] for value in parsed_dates if len(value[0]) > 10), day)
    expected_day = instant(expected["expectedPublishedAt"]).astimezone(CHINA).date().isoformat()
    checks = {
        "title": bool(title and title == _clean(expected["expectedTitle"])),
        "account": bool(account and account in {_clean(name) for name in expected["expectedAccountNames"]}),
        "publishedDay": bool(day and day == expected_day and day <= observed_at.astimezone(CHINA).date().isoformat()),
        "biz": bool(page_biz and page_biz == expected["expectedBiz"]),
        "articleBody": bool(parser.has_content and parser.content_chars),
    }
    extracted = {"title": title, "account": account, "publishedAt": published,
                 "publishedDay": day, "biz": page_biz}
    assert_safe(extracted)
    verified = all(checks.values())
    return {"status": "original_metadata_verified" if verified else "original_metadata_unverified",
            "extracted": extracted, "matches": checks, "originalVerified": verified, "factVerified": False,
            "dateMatchGranularity": "day", "dateMatchTimezone": "Asia/Shanghai",
            "verificationScope": "independently_read_original_page_metadata",
            "publisherOfficialStatus": "not_attested", "bodySha256": _sha(body.encode()),
            "articleTextCharacters": parser.content_chars}


def _scheduler_available(snapshot, now):
    pause = snapshot["platforms"].get("wechat", {})
    if pause.get("pauseReason") and (not pause.get("pauseUntil") or instant(pause["pauseUntil"]) > now):
        raise ContractError("original_probe_platform_paused")
    # A coordinator's other platform/query lease also fences this stop-lifting probe.
    for row in [*snapshot["platforms"].values(), *snapshot["queries"].values()]:
        if ((row.get("leaseUntil") and instant(row["leaseUntil"]) > now)
                or (row.get("leaseAttemptId") and not row.get("leaseUntil"))):
            raise ContractError("original_probe_active_lease")


def _no_unfinished_orchestration(root, roots):
    parent = output_path(root, "orchestration/.check", repo_roots=roots).parent
    if not parent.exists():
        return
    children = list(parent.iterdir())
    if len(children) > 1000:
        raise ContractError("shadow_run_history_limit")
    for child in children:
        prefix = run_prefix(child.name)
        if child.is_symlink() or not child.is_dir():
            raise GuardError("shadow_run_directory")
        if output_path(root, prefix + "/intent.json", repo_roots=roots).exists():
            if (not output_path(root, prefix + "/report.json", repo_roots=roots).exists()
                    or not load(root, prefix + "/report.json", roots).get("pipelineComplete")):
                raise ContractError("shadow_recovery_required")


def run_once(*, state_dir, runtime_file, samples_file, grant_file=None, live=False,
             wall_seconds=120, clock=None, monotonic=None, sleep=None, transport_factory=None):
    clock = clock or (lambda: datetime.now(UTC))
    monotonic, sleep = monotonic or time.monotonic, sleep or time.sleep
    transport_factory = transport_factory or PublicTransport
    if type(wall_seconds) is not int or not 1 <= wall_seconds <= 150:
        raise ContractError("original_probe_wall_limit")
    root = private_root(state_dir, (ROOT,))
    require_stop_owner(root, (ROOT,))
    raw_runtime = _private_input(root, runtime_file, (ROOT,))
    baseline = validate(decode(raw_runtime), expected_kind="runtime_config")
    if baseline["enabled"] or any(row["enabled"] for row in baseline["platforms"].values()):
        raise ContractError("original_probe_disabled_runtime_required")
    if runtime_paths(baseline, repo_root=ROOT, runtime_file=runtime_file) != root:
        raise GuardError("state_directory_mismatch")
    roots = (ROOT, *([Path(baseline["mediacrawlerDir"])] if baseline["mediacrawlerDir"] else []))
    private_root(root, roots)
    if read_private(root, STOP_FILE, roots, maximum=MAX_LINE) != b'{"stop":true}\n':
        raise ContractError("bounded_stop_marker_required")
    raw_samples = _private_input(root, samples_file, roots)
    prepared = prepare_samples(decode(raw_samples))
    public_samples = [item for item, _ in prepared]
    # Stable across input formatting and sample ordering; no random replay switch.
    probe_id = digest({"version": VERSION, "samples": sorted(public_samples, key=lambda item: item["canonicalUrl"])})
    prefix = "wechat-rss-original-probes/" + probe_id
    for name in ("input.json", "intent.json", "receipt.json"):
        if output_path(root, prefix + "/" + name, repo_roots=roots).exists():
            raise ContractError("original_probe_already_recorded")
    _scheduler_available(read_state(root, repo_roots=roots), clock())
    _no_unfinished_orchestration(root, roots)
    grant = decode(_private_input(root, grant_file, roots)) if grant_file is not None else None
    preview = {"schemaVersion": 1, "version": VERSION, "probeId": probe_id, "status": "preview",
               "liveExecuted": False, "writesPerformed": False, "mode": "shadow", "publish": False,
               "inputSha256": _sha(raw_samples), "sourceRuntimeHash": _sha(raw_runtime),
               "samples": public_samples, "limits": {"samples": len(prepared), "requestsPerSample": 1,
               "maxRequests": len(prepared), "wallSeconds": wall_seconds, "followRedirects": False},
               "requestGrantRequired": grant is None, "rssObservationsChanged": False}
    assert_safe(preview)
    if not live:
        return preview
    if grant is None:
        raise ContractError("wechat_request_grant_required")
    before = protected_snapshot(ROOT)
    started, deadline = clock(), monotonic() + wall_seconds
    rows = [{**item, "status": "not_requested", "requests": 0, "quotaDebits": 0} for item in public_samples]
    stop_reason, wrote_intent = None, False
    try:
        with stopped_run_lock(root, roots):
            if _private_input(root, runtime_file, roots) != raw_runtime:
                raise ContractError("original_probe_runtime_changed")
            if _private_input(root, samples_file, roots) != raw_samples:
                raise ContractError("original_probe_input_changed")
            _scheduler_available(read_state(root, repo_roots=roots), clock())
            _no_unfinished_orchestration(root, roots)
            # The full URLs occur only in this immutable private input copy.
            _private_directory(root, prefix, roots)
            write_private(root, prefix + "/input.json", raw_samples, roots)
            save(root, prefix + "/intent.json", {**preview, "status": "intent",
                 "startedAt": utc(started), "requestGrantHash": digest(grant),
                 "privateInputRef": prefix + "/input.json"}, roots, exclusive=True)
            wrote_intent = True
            with SchedulerStore(root, repo_roots=roots) as store:
                for index, (expected, target) in enumerate(prepared):
                    debits = [0]
                    attempt_id = str(uuid5(NAMESPACE_URL, VERSION + ":" + probe_id + ":" + expected["candidateId"]))

                    def before_request():
                        # PublicTransport validates each redirect first; the second
                        # request never reaches quota debit or the HTTP connection.
                        if debits[0] >= 1:
                            raise FetchError("schema_error", "ORIGINAL_REDIRECT_NOT_REQUESTED")
                        try:
                            if stopped(root, roots):
                                raise ContractError("original_probe_stop_requested")
                            if _private_input(root, runtime_file, roots) != raw_runtime:
                                raise ContractError("original_probe_runtime_changed")
                            _scheduler_available(store.snapshot(), clock())
                            delay = store.request_slot(clock())
                            if monotonic() + delay >= deadline:
                                raise FetchError("timeout", "JOB_DEADLINE")
                            sleep(delay)
                            if stopped(root, roots):
                                raise ContractError("original_probe_stop_requested")
                            if _private_input(root, runtime_file, roots) != raw_runtime:
                                raise ContractError("original_probe_runtime_changed")
                            _scheduler_available(store.snapshot(), clock())
                            if monotonic() >= deadline:
                                raise FetchError("timeout", "JOB_DEADLINE")
                            store.consume_request(grant, attempt_id, clock())
                            debits[0] += 1
                        except (ContractError, GuardError) as exc:
                            raise FetchError("cancelled", _code(exc).upper()) from None

                    transport = transport_factory(before_request=before_request, deadline=deadline,
                                                  monotonic=monotonic, sleep=sleep)
                    row = rows[index]
                    try:
                        response = transport.get(target)
                        if response.url != target:
                            raise FetchError("schema_error", "ORIGINAL_UNEXPECTED_RESPONSE_URL")
                        row.update(inspect_original(response.body, expected, clock()))
                    except FetchError as exc:
                        row.update(status=exc.status, errorCode=_code(exc), originalVerified=False, factVerified=False)
                        if exc.code == "UNSAFE_DESTINATION" and exc.destination_class is not None:
                            row["destinationFailureClass"] = exc.destination_class
                            if exc.destination_stage is not None:
                                row["destinationFailureStage"] = exc.destination_stage
                        if exc.code == "ORIGINAL_REDIRECT_NOT_REQUESTED" or exc.code in UNSAFE:
                            row["redirectFollowed"] = False
                        reason = PAUSES.get(exc.status)
                        if reason:
                            store.note_external_pause("wechat", reason, clock(), retry_after=exc.retry_after)
                            stop_reason = _code(exc)
                        elif exc.code in UNSAFE or exc.code == "ORIGINAL_UNEXPECTED_RESPONSE_URL" or exc.status in {"cancelled", "timeout"}:
                            stop_reason = _code(exc)
                    except Exception as exc:
                        row.update(status="blocked", errorCode=_code(exc))
                        stop_reason = _code(exc)
                    finally:
                        row["requests"] = transport.requests
                        row["quotaDebits"] = store.request_count(attempt_id)
                    if stop_reason:
                        break
    except Exception as exc:
        if not wrote_intent:
            raise
        stop_reason = _code(exc)
    if not wrote_intent:
        raise ContractError("original_probe_intent_missing")
    try:
        stop_restored = read_private(root, STOP_FILE, roots, maximum=MAX_LINE) == b'{"stop":true}\n'
    except (ContractError, GuardError, OSError):
        stop_restored = False
    try:
        runtime_unchanged = _private_input(root, runtime_file, roots) == raw_runtime
    except (ContractError, GuardError, OSError):
        runtime_unchanged = False
    production_unchanged = True
    try:
        assert_unchanged(before, repo_root=ROOT)
    except (GuardError, OSError):
        production_unchanged = False
    receipt = {"schemaVersion": 1, "version": VERSION, "probeId": probe_id,
               "status": "stopped" if stop_reason else "complete", "stopReason": stop_reason,
               "startedAt": utc(started), "completedAt": utc(clock()), "inputSha256": _sha(raw_samples),
               "sourceRuntimeHash": _sha(raw_runtime), "privateInputRef": prefix + "/input.json",
               "mode": "shadow", "publish": False, "samples": rows,
               "requests": sum(row["requests"] for row in rows), "quotaDebits": sum(row["quotaDebits"] for row in rows),
               "originalVerified": sum(row["originalVerified"] for row in rows), "factVerified": False,
               "stopRestored": stop_restored, "sourceRuntimeUnchanged": runtime_unchanged,
               "productionChanged": not production_unchanged, "rssObservationsChanged": False,
               "liveExecuted": any(row["requests"] for row in rows),
               "ok": not stop_reason and stop_restored and runtime_unchanged and production_unchanged}
    save(root, prefix + "/receipt.json", receipt, roots, exclusive=True)
    return {**receipt, "receiptPath": prefix + "/receipt.json"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--runtime-config", type=Path, required=True)
    parser.add_argument("--samples", type=Path, required=True)
    parser.add_argument("--grant", type=Path)
    parser.add_argument("--wall-seconds", type=int, default=120)
    parser.add_argument("--live", action="store_true", help="Execute this immutable probe once; default is read-only preview")
    args = parser.parse_args(argv)
    try:
        result = run_once(state_dir=args.state_dir, runtime_file=args.runtime_config, samples_file=args.samples,
                          grant_file=args.grant, live=args.live, wall_seconds=args.wall_seconds)
    except Exception as exc:
        result = {"ok": False, "status": "blocked", "errorCode": _code(exc), "publish": False}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("ok", result.get("status") == "preview") else 2


if __name__ == "__main__":
    sys.exit(main())
