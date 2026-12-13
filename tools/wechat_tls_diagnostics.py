"""Inspect local TLS trust configuration without network or credential reads."""
from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import ssl
import sys

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.social.adapters.wechat_transport import _verified_tls_context


def _summary(context):
    return {
        "checkHostname": context.check_hostname,
        "verifyMode": context.verify_mode.name,
        "certificateStore": context.cert_store_stats(),
    }


def diagnose():
    configured = {name: name in os.environ for name in ("SSL_CERT_FILE", "SSL_CERT_DIR")}
    defaults = ssl.get_default_verify_paths()
    report = {
        "schemaVersion": 1,
        "pythonVersion": platform.python_version(),
        "networkRequests": 0,
        "explicitCaEnvironment": configured,
        "defaultPaths": {
            "cafileExists": bool(defaults.cafile and Path(defaults.cafile).is_file()),
            "capathExists": bool(defaults.capath and Path(defaults.capath).is_dir()),
        },
        "certifi": {"installed": False, "bundleExists": False},
        "defaultContext": None,
        "effectiveContext": None,
        "errors": [],
        "ok": False,
    }
    try:
        import certifi
    except ModuleNotFoundError as exc:
        if exc.name != "certifi":
            report["errors"].append({"stage": "certifi_import", "type": type(exc).__name__})
    else:
        report["certifi"]["installed"] = True
        try:
            report["certifi"]["bundleExists"] = Path(certifi.where()).is_file()
        except (OSError, ValueError) as exc:
            report["errors"].append({"stage": "certifi_bundle", "type": type(exc).__name__})
    report["certifiAugmentationEnabled"] = report["certifi"]["installed"] and not any(configured.values())
    try:
        report["defaultContext"] = _summary(ssl.create_default_context())
    except (OSError, ValueError) as exc:
        report["errors"].append({"stage": "default_context", "type": type(exc).__name__})
    try:
        report["effectiveContext"] = _summary(_verified_tls_context())
    except (OSError, ValueError, ImportError) as exc:
        report["errors"].append({"stage": "effective_context", "type": type(exc).__name__})
    effective = report["effectiveContext"]
    report["ok"] = bool(
        effective and effective["checkHostname"]
        and effective["verifyMode"] == "CERT_REQUIRED"
        and not report["errors"]
    )
    # A capath can load CA certificates lazily during the handshake. Counts are
    # diagnostic evidence, not proof that a remote site's chain will validate.
    return report


def main():
    report = diagnose()
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
