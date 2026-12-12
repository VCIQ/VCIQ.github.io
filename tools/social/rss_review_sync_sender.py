"""Explicit, bounded outbound replication to the private VCIQ review endpoint."""
from __future__ import annotations

import copy
import getpass
import http.client
import json
import os
import re
import ssl
import subprocess
import sys
from functools import partial
from pathlib import Path

from .contracts import ContractError
from .guard import GuardError
from .review_cli import settings
from .rss_review_snapshot import canonical, export_snapshot, MAX_BYTES
from .rss_review_sync_preview import sync_preview
from .rss_review_proxy import resolve_proxy, curl_proxy_arguments

HOST = "vciq-tracking-console.pages.dev"
PATH = "/api/tracking-admin/v1/rss-review/sync"
MAX_RECEIPT = 8192
TIMEOUT = 15
CURL_CONNECT_TIMEOUT = 30
CURL_UPLOAD_TIMEOUT = 90
CURL_PROCESS_TIMEOUT = 95
HASH = re.compile(r"[a-f0-9]{64}")
ORDER = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{9}Z")
KEYCHAIN_SERVICE = "VCIQ RSS Review Sync"
KEYCHAIN_AUTH_TIMEOUT = 60


def keychain_credentials(*, runner=subprocess.run, platform=sys.platform):
    """Read only the two explicitly designated, user-created Mac keychain items."""
    if platform != "darwin":
        raise ContractError("rss_sync_keychain_unavailable")
    values = []
    for account in ("client-id", "client-secret"):
        try:
            result = runner(
                ["/usr/bin/security", "find-generic-password",
                 "-s", KEYCHAIN_SERVICE, "-a", account, "-w",
                 str(Path.home() / "Library" / "Keychains" / "login.keychain-db")],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=KEYCHAIN_AUTH_TIMEOUT, check=False,
            )
            if result.returncode != 0 or not 0 < len(result.stdout) <= 514:
                raise ValueError
            value = result.stdout.decode("ascii")
            if value.endswith("\n"):
                value = value[:-1]
            if not re.fullmatch(r"[\x21-\x7e]{1,512}", value):
                raise ValueError
            values.append(value)
        except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
            # Never echo keychain output, account secrets, or OS error messages.
            raise ContractError("rss_sync_keychain_unavailable") from None
    return tuple(values)


def credentials(environ, *, interactive=False, prompt=getpass.getpass,
                keychain=keychain_credentials):
    if environ.get("VCIQ_RSS_SYNC_LIVE") != "confirmed":
        raise ContractError("rss_sync_not_enabled")
    client_id = environ.get("VCIQ_RSS_SYNC_CLIENT_ID", "")
    secret = environ.get("VCIQ_RSS_SYNC_CLIENT_SECRET", "")
    keychain_mode = environ.get("VCIQ_RSS_SYNC_KEYCHAIN", "")
    if keychain_mode not in {"", "confirmed"}:
        raise ContractError("rss_sync_credentials_unavailable")
    if keychain_mode == "confirmed":
        if client_id or secret:
            raise ContractError("rss_sync_credentials_ambiguous")
        client_id, secret = keychain()
    if not client_id and not secret and interactive:
        client_id = prompt("Dedicated RSS Access Client ID (hidden): ")
        secret = prompt("Dedicated RSS Access Client Secret (hidden): ")
    # Reject empty, ambiguous and header-injection credentials. No value is logged.
    if not all(isinstance(s, str) and re.fullmatch(r"[\x21-\x7e]{1,512}", s)
               for s in (client_id, secret)):
        raise ContractError("rss_sync_credentials_unavailable")
    return client_id, secret


def verified_tls_context():
    """Use the installed CA bundle when available, without weakening TLS."""
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def transport(raw, client_id, secret):
    # No environment proxies, alternate host, redirects or automated retries.
    connection = http.client.HTTPSConnection(HOST, 443, timeout=TIMEOUT,
                                             context=verified_tls_context())
    try:
        connection.request("POST", PATH, body=raw, headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "CF-Access-Client-Id": client_id,
            "CF-Access-Client-Secret": secret,
            "Cache-Control": "no-store",
        })
        response = connection.getresponse()
        if response.status != 200:
            return response.status, b""
        if not (response.getheader("Content-Type") or "").lower().startswith("application/json"):
            raise ContractError("rss_sync_invalid_receipt")
        result = response.read(MAX_RECEIPT + 1)
        if len(result) > MAX_RECEIPT:
            raise ContractError("rss_sync_invalid_receipt")
        return response.status, result
    finally:
        connection.close()


def _curl_quote(value):
    """Quote curl config syntax; preserve UTF-8 and literal JSON escapes."""
    return '"' + (value.replace("\\", "\\\\").replace('"', '\\"')
                  .replace("\r", "\\r").replace("\n", "\\n")
                  .replace("\t", "\\t").replace("\v", "\\v")) + '"'


def _curl_config(raw, client_id, secret):
    # data-binary treats a leading @ as a file. Only a bounded JSON object is
    # admissible here; the full snapshot contract was checked by send_snapshot.
    if (not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES
            or not raw.startswith(b"{") or not raw.endswith(b"}")
            or b"\0" in raw):
        raise ContractError("rss_sync_snapshot_size")
    if not all(isinstance(value, str) and re.fullmatch(r"[\x21-\x7e]{1,512}", value)
               for value in (client_id, secret)):
        raise ContractError("rss_sync_credentials_unavailable")
    try:
        body = raw.decode("utf-8")
    except UnicodeError:
        raise ContractError("rss_sync_snapshot_size") from None
    headers = ["Content-Type: application/json", "Accept: application/json",
               "Cache-Control: no-store", "CF-Access-Client-Id: " + client_id,
               "CF-Access-Client-Secret: " + secret]
    lines = ["header = " + _curl_quote(value) for value in headers]
    lines.append("data-binary = " + _curl_quote(body))
    # One stdin carries both headers and body. Neither enters argv or a file.
    return ("\n".join(lines) + "\n").encode("utf-8")


class CurlTransferError(ContractError):
    def __init__(self, diagnostics):
        super().__init__("rss_sync_transport_failed")
        self.diagnostics = diagnostics


def _curl_diagnostics(result):
    exit_code = result.returncode if type(result.returncode) is int else None
    diagnostics = {"curlExitCode": exit_code, "httpStatus": None,
                   "failureKind": {
                       6: "dns_error", 7: "connection_error", 28: "timeout",
                       35: "tls_error", 52: "empty_response", 55: "send_error",
                       56: "receive_error", 60: "tls_certificate_error",
                       63: "response_too_large", 92: "http_protocol_error",
                   }.get(exit_code, "invalid_response" if exit_code == 0 else "network_error")}
    if not isinstance(result.stdout, bytes):
        return diagnostics, None
    number = rb"([0-9]{1,8}(?:\.[0-9]{1,9})?)"
    pattern = (rb"\nVCIQ_RESPONSE_META:([0-9]{3})\t([^\r\n\t]*)\t"
               + number + rb"\t" + number + rb"\t" + number + rb"\t"
               + number + rb"\t" + number + rb"(?:\t([0-9]{3}))?\n\Z")
    match = re.search(pattern, result.stdout)
    if match is None:
        return diagnostics, None
    status = int(match.group(1))
    diagnostics["httpStatus"] = status if 100 <= status <= 599 else None
    for field, group in (("connectSeconds", 3), ("tlsSeconds", 4),
                         ("firstByteSeconds", 5), ("totalSeconds", 6)):
        diagnostics[field] = round(float(match.group(group)), 3)
    uploaded = float(match.group(7))
    diagnostics["uploadedBytes"] = int(uploaded) if uploaded.is_integer() else None
    if match.group(8) is not None:
        proxy_status = int(match.group(8))
        diagnostics["proxyConnectStatus"] = proxy_status if 100 <= proxy_status <= 599 else None
    if match.start() <= MAX_RECEIPT:
        try:
            value = json.loads(result.stdout[:match.start()])
            known = {"sync_disabled", "invalid_request", "access_denied",
                     "snapshot_unavailable", "snapshot_rejected"}
            error = value.get("error") if isinstance(value, dict) else None
            if isinstance(error, str) and error in known:
                diagnostics["responseError"] = error
        except (ValueError, UnicodeError):
            pass
    return diagnostics, match


def curl_transport(raw, client_id, secret, *, runner=subprocess.run, proxy_url=None):
    config = _curl_config(raw, client_id, secret)
    command = ["/usr/bin/curl", "-q", "--silent", "--show-error",
               *curl_proxy_arguments(proxy_url),
               "--proto", "=https", "--connect-timeout", str(CURL_CONNECT_TIMEOUT),
               "--max-time", str(CURL_UPLOAD_TIMEOUT), "--max-filesize", str(MAX_RECEIPT),
               "--request", "POST", "--config", "-",
               "--write-out", "\nVCIQ_RESPONSE_META:%{http_code}\t%{content_type}"
               "\t%{time_connect}\t%{time_appconnect}\t%{time_starttransfer}"
               "\t%{time_total}\t%{size_upload}\t%{http_connect}\n",
               "https://" + HOST + PATH]
    # Do not inherit TLS key logging, CA overrides, proxy or credential env.
    # The absolute binary and macOS system trust store need no shell environment.
    try:
        result = runner(command, input=config, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL, timeout=CURL_PROCESS_TIMEOUT, check=False, env={})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CurlTransferError({"curlExitCode": None, "httpStatus": None,
                                 "failureKind": "process_timeout" if isinstance(exc, subprocess.TimeoutExpired)
                                 else "execution_failed"}) from None
    diagnostics, match = _curl_diagnostics(result)
    if result.returncode != 0 or match is None or diagnostics["httpStatus"] is None:
        raise CurlTransferError(diagnostics)
    status = diagnostics["httpStatus"]
    if status != 200:
        # Return only an allowlisted machine code; never retain an error page.
        error = diagnostics.get("responseError")
        return status, canonical({"error": error}) if error else b""
    if (match.start() > MAX_RECEIPT
            or match.group(2).split(b";", 1)[0].strip().lower() != b"application/json"):
        raise CurlTransferError({**diagnostics, "failureKind": "invalid_receipt"})
    return status, result.stdout[:match.start()]


def selected_transport(environ):
    name = environ.get("VCIQ_RSS_SYNC_TRANSPORT", "python")
    if name not in {"python", "curl"}:
        raise ContractError("rss_sync_transport_unavailable")
    _, proxy_url = resolve_proxy(environ)
    if proxy_url and name != "curl":
        raise ContractError("rss_sync_proxy_requires_curl")
    sender = partial(curl_transport, proxy_url=proxy_url) if proxy_url else curl_transport
    return name, sender if name == "curl" else transport


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ContractError("rss_sync_invalid_receipt")
        obj[key] = value
    return obj


def verify_receipt(raw, preview):
    try:
        if len(raw) > MAX_RECEIPT:
            raise ValueError
        receipt = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        keys = {"outcome", "contentSha256", "payloadSha256", "observedOrder", "counts", "publish"}
        if not isinstance(receipt, dict) or set(receipt) != keys:
            raise ValueError
        outcome = receipt["outcome"]
        if (outcome not in {"initialize", "replace", "advance_watermark", "unchanged"}
                or receipt["publish"] is not False
                or receipt["contentSha256"] != preview["contentSha256"]
                or not isinstance(receipt["payloadSha256"], str)
                or not HASH.fullmatch(receipt["payloadSha256"])
                or not isinstance(receipt["observedOrder"], str)
                or not ORDER.fullmatch(receipt["observedOrder"])
                or receipt["observedOrder"] < preview["generatedOrder"]
                or canonical(receipt["counts"]) != canonical(preview["counts"])):
            raise ValueError
        if outcome in {"initialize", "replace"} and (
                receipt["payloadSha256"] != preview["payloadSha256"]
                or receipt["observedOrder"] != preview["generatedOrder"]):
            raise ValueError
    except (TypeError, ValueError, KeyError, UnicodeError):
        raise ContractError("rss_sync_invalid_receipt") from None
    return receipt


def prepare_snapshot(envelope):
    """Freeze one request body and detach receipt expectations from the caller."""
    preview = copy.deepcopy(sync_preview(envelope))
    raw = canonical(envelope)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ContractError("rss_sync_snapshot_size")
    return raw, preview


def send_prepared_snapshot(prepared, client_id, secret, *, send=transport):
    """Send an already validated immutable body once; never retry."""
    raw, preview = prepared
    try:
        status, result = send(raw, client_id, secret)
    except CurlTransferError as exc:
        return {"ok": False, "error": "rss_sync_transport_or_receipt_failure",
                "cloudWriteConfirmed": False, "outcomeUnknown": True,
                "requestAttempts": 1, "publish": False, **exc.diagnostics}
    except Exception:
        # A connection error may happen after a server commit: never claim no write.
        return {"ok": False, "error": "rss_sync_transport_or_receipt_failure",
                "cloudWriteConfirmed": False, "outcomeUnknown": True,
                "requestAttempts": 1, "publish": False}
    if status != 200:
        details = {}
        try:
            error = json.loads(result).get("error")
            if isinstance(error, str) and error in {
                    "sync_disabled", "invalid_request", "access_denied",
                    "snapshot_unavailable", "snapshot_rejected"}:
                details["responseError"] = error
        except (AttributeError, TypeError, ValueError, UnicodeError):
            pass
        return {"ok": False, "error": "rss_sync_http_rejected", "httpStatus": status,
                "cloudWriteConfirmed": False, "outcomeUnknown": status >= 500,
                "requestAttempts": 1, "publish": False, **details}
    try:
        receipt = verify_receipt(result, preview)
    except ContractError:
        return {"ok": False, "error": "rss_sync_invalid_receipt",
                "cloudWriteConfirmed": False, "outcomeUnknown": True,
                "requestAttempts": 1, "publish": False}
    return {**receipt, "ok": True, "cloudWriteConfirmed": True,
            "requestAttempts": 1, "localWritesPerformed": False}


def send_snapshot(envelope, client_id, secret, *, send=transport):
    return send_prepared_snapshot(prepare_snapshot(envelope), client_id, secret, send=send)


def repeat_snapshot(envelope, client_id, secret, *, send=transport):
    """Explicit two-request acceptance, with no second send after an unconfirmed first."""
    prepared = prepare_snapshot(envelope)
    first = send_prepared_snapshot(prepared, client_id, secret, send=send)
    first_confirmed = first.get("ok") is True and first.get("cloudWriteConfirmed") is True
    result = {
        "ok": False, "cloudWriteConfirmed": first_confirmed,
        "firstWriteConfirmed": first_confirmed,
        "firstOutcomeUnknown": first.get("outcomeUnknown", False) is True,
        "replayAttempted": False, "replayVerified": False, "replayOutcomeUnknown": False,
        "requestAttempts": 1, "publish": False, "localWritesPerformed": False,
        "firstAttempt": first,
    }
    if not first_confirmed:
        return {**result, "error": "rss_sync_repeat_first_unconfirmed"}

    # Reuse exactly the same bytes and receipt expectations. This is an
    # intentional acceptance request, never a retry of a failed operation.
    replay = send_prepared_snapshot(prepared, client_id, secret, send=send)
    result.update({
        "replayAttempted": True, "requestAttempts": 2, "replayAttempt": replay,
        "replayOutcomeUnknown": replay.get("outcomeUnknown", False) is True,
    })
    if replay.get("ok") is not True or replay.get("cloudWriteConfirmed") is not True:
        return {**result, "error": "rss_sync_repeat_replay_unconfirmed"}

    matching = all(replay[key] == first[key] for key in (
        "contentSha256", "payloadSha256", "observedOrder", "counts",
    ))
    if (replay["outcome"] != "unchanged" or not matching
            or first["publish"] is not False or replay["publish"] is not False):
        return {**result, "error": "rss_sync_repeat_receipt_mismatch"}
    return {**result, "ok": True, "replayVerified": True}


def run(state: Path, *, repeat_check=False):
    try:
        transport_name, send = selected_transport(os.environ)
        client_id, secret = credentials(os.environ, interactive=sys.stdin.isatty() and sys.stderr.isatty())
        root, roots = settings(state, state / "runtime.json")
        envelope = export_snapshot(root, roots)
        operation = repeat_snapshot if repeat_check else send_snapshot
        result = {**operation(envelope, client_id, secret, send=send),
                  "transport": transport_name,
                  "proxyMode": os.environ.get("VCIQ_RSS_SYNC_PROXY", "direct")}
    except (ContractError, GuardError) as exc:
        result = {"ok": False, "error": exc.code, "requestAttempts": 0,
                  "cloudWriteConfirmed": False, "publish": False}
    except Exception:
        result = {"ok": False, "error": "rss_sync_preparation_failed", "requestAttempts": 0,
                  "cloudWriteConfirmed": False, "publish": False}
    if repeat_check:
        for key in ("firstWriteConfirmed", "firstOutcomeUnknown", "replayAttempted",
                    "replayVerified", "replayOutcomeUnknown", "localWritesPerformed"):
            result.setdefault(key, False)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["ok"] else 2
