"""Explicit use of the Mac's existing local HTTPS proxy; no settings changes."""
from __future__ import annotations

import re
import subprocess
import sys

from .contracts import ContractError


def parse_system_proxy(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 32768:
        raise ContractError("rss_sync_system_proxy_unavailable")
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeError:
        raise ContractError("rss_sync_system_proxy_unavailable") from None
    if not lines or lines[0].strip() != "<dictionary> {":
        raise ContractError("rss_sync_system_proxy_unavailable")
    fields, depth = {}, 0
    for line in lines:
        text = line.strip()
        if text.endswith("<dictionary> {") or text.endswith("<array> {"):
            depth += 1
            continue
        if text == "}":
            depth -= 1
            if depth < 0:
                raise ContractError("rss_sync_system_proxy_unavailable")
            continue
        if depth == 1:
            match = re.fullmatch(r"(HTTPSEnable|HTTPSProxy|HTTPSPort)\s*:\s*(.*)", text)
            if match:
                key, value = match.groups()
                if key in fields:
                    raise ContractError("rss_sync_system_proxy_unavailable")
                fields[key] = value.strip()
    if depth != 0 or fields.get("HTTPSEnable") != "1":
        raise ContractError("rss_sync_system_https_proxy_unavailable")
    host, port = fields.get("HTTPSProxy", ""), fields.get("HTTPSPort", "")
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ContractError("rss_sync_proxy_must_be_loopback")
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ContractError("rss_sync_system_proxy_unavailable")
    address = "[::1]" if host == "::1" else "127.0.0.1"
    return "http://" + address + ":" + str(int(port))


def system_proxy_url(*, runner=subprocess.run, platform=sys.platform):
    if platform != "darwin":
        raise ContractError("rss_sync_system_proxy_unavailable")
    try:
        result = runner(["/usr/sbin/scutil", "--proxy"], stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                        timeout=5, check=False, env={})
        if result.returncode != 0:
            raise ContractError("rss_sync_system_proxy_unavailable")
        return parse_system_proxy(result.stdout)
    except (OSError, subprocess.TimeoutExpired):
        raise ContractError("rss_sync_system_proxy_unavailable") from None


def resolve_proxy(environ, *, reader=system_proxy_url):
    mode = environ.get("VCIQ_RSS_SYNC_PROXY", "direct")
    if mode == "direct":
        return mode, None
    if mode != "system":
        raise ContractError("rss_sync_proxy_mode_unavailable")
    proxy_url = reader()
    curl_proxy_arguments(proxy_url)  # Validate even an injected resolver result.
    return mode, proxy_url


def curl_proxy_arguments(proxy_url=None):
    if proxy_url is None:
        return ["--ipv4", "--noproxy", "*"]
    if not isinstance(proxy_url, str):
        raise ContractError("rss_sync_proxy_must_be_loopback")
    match = re.fullmatch(r"http://(127\.0\.0\.1|\[::1\]):([0-9]{1,5})", proxy_url)
    if not match or not 1 <= int(match.group(2)) <= 65535:
        raise ContractError("rss_sync_proxy_must_be_loopback")
    # HTTPS remains end-to-end through CONNECT. Standard --header values are
    # sent inside TLS, never as --proxy-header values on the local CONNECT.
    return ["--proxy", proxy_url, "--proxytunnel", "--noproxy", ""]
