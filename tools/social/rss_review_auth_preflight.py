"""Probe the dedicated Access identity without sending any RSS material.

The query parameter intentionally causes the deployed sync handler to reject
the request before any database access, even if live sync is enabled.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import socket
import ssl
import subprocess
from functools import partial

from .contracts import ContractError
from .rss_review_sync_sender import HOST, PATH, CURL_CONNECT_TIMEOUT, _curl_diagnostics, keychain_credentials, verified_tls_context
from .rss_review_proxy import resolve_proxy, curl_proxy_arguments

PROBE_PATH = PATH + "?auth_preflight=1"
KNOWN = {"sync_disabled", "invalid_request", "access_denied", "snapshot_unavailable"}
TIMEOUT = 30


def failure_kind(exc):
    # Emit classifications only: exceptions may contain private request data.
    if isinstance(exc, socket.gaierror):
        return "dns_error"
    if isinstance(exc, ssl.SSLCertVerificationError):
        return "tls_certificate_error"
    if isinstance(exc, ssl.SSLError):
        return "tls_error"
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, ConnectionError):
        return "connection_error"
    if isinstance(exc, http.client.HTTPException):
        return "http_protocol_error"
    if isinstance(exc, OSError):
        return "network_error"
    return "unexpected_transport_error"


def probe(identity=None, *, factory=http.client.HTTPSConnection):
    headers = {"Content-Type": "application/json", "Accept": "application/json",
               "Cache-Control": "no-store", "Connection": "close"}
    if identity is not None:
        headers["CF-Access-Client-Id"], headers["CF-Access-Client-Secret"] = identity
    connection = factory(HOST, 443, timeout=TIMEOUT, context=verified_tls_context())
    stage = "connect"
    code = None
    try:
        connection.connect()
        stage = "request"
        connection.request("POST", PROBE_PATH, body=b"{}", headers=headers)
        stage = "response_headers"
        response = connection.getresponse()
        code = response.status
        error = None
        if (response.getheader("Content-Type") or "").lower().startswith("application/json"):
            stage = "response_body"
            raw = response.read(4097)
            if len(raw) <= 4096:
                try:
                    value = json.loads(raw)
                    if isinstance(value, dict) and isinstance(value.get("error"), str):
                        error = value["error"] if value["error"] in KNOWN else None
                except (ValueError, UnicodeError):
                    pass
        return {"httpStatus": code, "error": error,
                "authorized": identity is not None and (code, error) in {(503, "sync_disabled"), (400, "invalid_request")},
                "articleBytesSent": 0}
    except Exception as exc:
        return {"httpStatus": code, "error": "auth_preflight_transport_failed",
                "failureStage": stage, "failureKind": failure_kind(exc),
                "authorized": False, "articleBytesSent": 0}
    finally:
        connection.close()


def curl_probe(identity=None, *, runner=subprocess.run, proxy_url=None):
    """Bounded alternate HTTPS probe; credentials remain in local stdin only."""
    headers = ["Content-Type: application/json", "Accept: application/json",
               "Cache-Control: no-store"]
    if identity is not None:
        if len(identity) != 2 or not all(isinstance(v, str) and re.fullmatch(r"[\x21-\x7e]{1,512}", v) for v in identity):
            raise ContractError("rss_sync_credentials_unavailable")
        headers.extend(["CF-Access-Client-Id: " + identity[0],
                        "CF-Access-Client-Secret: " + identity[1]])
    command = ["/usr/bin/curl", "-q", "--silent", "--show-error",
               *curl_proxy_arguments(proxy_url),
               "--proto", "=https", "--connect-timeout", str(CURL_CONNECT_TIMEOUT),
               "--max-time", "40", "--max-filesize", "4096", "--request", "POST",
               "--header", "@-", "--data-binary", "{}",
               "--write-out", "\nVCIQ_RESPONSE_META:%{http_code}\t%{content_type}"
               "\t%{time_connect}\t%{time_appconnect}\t%{time_starttransfer}"
               "\t%{time_total}\t%{size_upload}\t%{http_connect}\n",
               "https://" + HOST + PROBE_PATH]
    try:
        result = runner(command, input=("\n".join(headers) + "\n").encode("ascii"),
                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                        timeout=45, check=False, env={})
    except (OSError, subprocess.TimeoutExpired):
        return {"httpStatus": None, "error": "auth_preflight_transport_failed",
                "failureKind": "curl_execution_failed", "authorized": False,
                "transport": "curl", "articleBytesSent": 0}
    diagnostics, match = _curl_diagnostics(result)
    code = diagnostics["httpStatus"]
    error = diagnostics.pop("responseError", None)
    complete = result.returncode == 0 and match is not None and match.start() <= 4096
    if not complete:
        error = "auth_preflight_transport_failed"
    else:
        diagnostics.pop("failureKind", None)
        if (error not in KNOWN or
                match.group(2).split(b";", 1)[0].strip().lower() != b"application/json"):
            error = None
    return {**diagnostics, "error": error,
            "authorized": identity is not None and complete
            and (code, error) in {(503, "sync_disabled"), (400, "invalid_request")},
            "transport": "curl", "articleBytesSent": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--keychain-check", action="store_true")
    mode.add_argument("--network-check", action="store_true")
    parser.add_argument("--transport", choices=("python", "curl"), default="python")
    args = parser.parse_args()
    try:
        proxy_mode, proxy_url = resolve_proxy(os.environ)
        if proxy_url and args.transport != "curl":
            raise ContractError("rss_sync_proxy_requires_curl")
    except ContractError as exc:
        print(json.dumps({"ok": False, "error": exc.code, "requestAttempts": 0,
                          "articleBytesSent": 0, "publish": False}))
        return 2
    selected_probe = partial(curl_probe, proxy_url=proxy_url) if args.transport == "curl" else probe
    if args.network_check:
        try:
            result = selected_probe()
            print(json.dumps({"ok": result["httpStatus"] is not None,
                              **result, "proxyMode": proxy_mode,
                              "requestAttempts": 1, "publish": False}, sort_keys=True))
            return 0 if result["httpStatus"] is not None else 2
        except Exception as exc:
            print(json.dumps({"ok": False, "failureKind": failure_kind(exc),
                              "requestAttempts": 0, "articleBytesSent": 0, "publish": False}))
            return 2
    try:
        identity = keychain_credentials()
    except ContractError as exc:
        print(json.dumps({"ok": False, "error": exc.code, "requestAttempts": 0,
                          "articleBytesSent": 0, "publish": False}))
        return 2
    except Exception:
        print(json.dumps({"ok": False, "error": "credential_preflight_failed",
                          "requestAttempts": 0, "articleBytesSent": 0, "publish": False}))
        return 2
    try:
        result = selected_probe(identity)
        print(json.dumps({"ok": result["authorized"], **result, "proxyMode": proxy_mode, "requestAttempts": 1,
                          "publish": False}, sort_keys=True))
        return 0 if result["authorized"] else 2
    except Exception:
        print(json.dumps({"ok": False, "error": "auth_preflight_transport_failed",
                          "requestAttempts": 1, "articleBytesSent": 0, "publish": False}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
