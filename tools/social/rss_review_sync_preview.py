"""Prepare a private RSS synchronization preview without any network or writes."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .contracts import ContractError
from .guard import GuardError
from .review_cli import settings
from .rss_review_snapshot import canonical, export_snapshot, MAX_BYTES


def sync_preview(envelope):
    """Match the cloud synchronization identity; omit only the export clock."""
    payload = envelope['payload']
    if (envelope.get('kind') != 'vciq_rss_review_snapshot' or envelope.get('schemaVersion') != 1
            or payload.get('mode') != 'shadow' or payload.get('publish') is not False
            or payload.get('readOnly') is not True or not payload.get('articles')):
        raise ContractError('rss_sync_preview_invalid')
    digest = hashlib.sha256(canonical(payload)).hexdigest()
    if digest != envelope.get('payloadSha256') or len(canonical(envelope)) + 1 > MAX_BYTES:
        raise ContractError('rss_sync_preview_digest_or_size')
    content = {k: v for k, v in payload.items() if k != 'generatedAt'}
    content['articles'] = sorted(({**a, 'leadTypes': sorted(a['leadTypes'])} for a in content['articles']),
                                 key=lambda a: a['signalId'])
    stamp = re.fullmatch(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(?:Z|\+00:00)', payload['generatedAt'])
    if not stamp:
        raise ContractError('rss_sync_preview_timestamp')
    return {
        'ok': True, 'mode': 'preview', 'publish': False, 'networkRequests': 0, 'writesPerformed': False,
        'contentSha256': hashlib.sha256(canonical(content)).hexdigest(),
        'payloadSha256': digest, 'generatedOrder': stamp[1] + '.' + (stamp[2] or '').ljust(9, '0') + 'Z',
        'bytes': len(canonical(envelope)) + 1, 'counts': payload['counts'], 'versions': payload['versions'],
    }


def run(state: Path):
    try:
        root, roots = settings(state, state / 'runtime.json')
        result = sync_preview(export_snapshot(root, roots))
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (ContractError, GuardError) as exc:
        print(json.dumps({'ok': False, 'error': exc.code, 'publish': False, 'networkRequests': 0, 'writesPerformed': False}))
        return 2
