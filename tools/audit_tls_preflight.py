#!/usr/bin/env python3
"""Read-only TLS trust-store readiness check; never changes trust settings."""
import json
import ssl
from pathlib import Path


def inspect_trust():
    paths = ssl.get_default_verify_paths()
    report = {
        "caFileExists": bool(paths.cafile and Path(paths.cafile).is_file()),
        "caDirectoryExists": bool(paths.capath and Path(paths.capath).is_dir()),
        "scope": "local-trust-store-only",
    }
    try:
        context = ssl.create_default_context()
        report.update(loadedCA=context.cert_store_stats()["x509_ca"],
                      certificateVerification=context.verify_mode == ssl.CERT_REQUIRED,
                      hostnameVerification=context.check_hostname)
    except (OSError, ssl.SSLError) as exc:
        report.update(status="context-error", errorType=type(exc).__name__)
        return report
    if not report["certificateVerification"] or not report["hostnameVerification"]:
        report["status"] = "unsafe-verification-settings"
    elif report["loadedCA"] > 0:
        report["status"] = "ready"
    elif report["caDirectoryExists"]:
        # OpenSSL may load directory-based anchors lazily. Zero eagerly
        # loaded certificates alone cannot establish an empty CA directory.
        report["status"] = "directory-trust-unverified"
    else:
        report["status"] = "no-trust-anchors"
    return report


def main():
    report = inspect_trust()
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "ready" else 2


if __name__ == "__main__":
    raise SystemExit(main())
