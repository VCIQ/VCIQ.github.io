#!/usr/bin/env python3
"""Opt-in, content-addressed local archival of existing private ledgers.

The archive directory must be provisioned by the operator. This command
does not enable a production sink, upload data, delete prior evidence,
or certify storage encryption or independent backups.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import secrets
from pathlib import Path

from .article_candidate_ledger import REPOSITORY_ROOT, private_ledger_path
from .inspect_candidate_ledger_archive import (
    _owner_only, _read_private_file, inspect_ledger_bytes,
)


def archive_ledger(source: Path, archive_dir: Path) -> dict:
    source = private_ledger_path(source)
    if archive_dir.is_symlink():
        raise ValueError('archive directory must not be a symlink')
    directory = archive_dir.resolve()
    if directory.is_relative_to(REPOSITORY_ROOT):
        raise ValueError('archive must be outside the repository checkout')
    info = directory.stat()
    if not stat.S_ISDIR(info.st_mode) or not _owner_only(info):
        raise ValueError('archive must be an existing owner-only directory')
    if source.is_relative_to(directory):
        raise ValueError('input ledger must be separate from the archive')

    data = _read_private_file(source)
    digest = hashlib.sha256(data).hexdigest()
    name = digest + '.json'
    checked = inspect_ledger_bytes(name, data)
    if checked['errors']:
        raise ValueError('invalid ledger: ' + ','.join(checked['errors']))

    # Write/fsync private staging bytes, then install the completed file
    # without replacing any existing archive name. A retry of the same
    # byte sequence is idempotent, but a conflicting file is an error.
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    temp = None
    try:
        opened = os.fstat(fd)
        if ((info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino)
                or not _owner_only(opened)):
            raise ValueError('archive directory changed during check')
        staged_name = '.archive-' + secrets.token_hex(16) + '.tmp'
        staged_fd = os.open(staged_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                            0o600, dir_fd=fd)
        temp = staged_name
        with os.fdopen(staged_fd, 'wb') as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        current = directory.stat()
        if (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError('archive directory changed during write')
        try:
            os.link(temp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            outcome = 'archived'
        except FileExistsError:
            if _read_private_file(name, dir_fd=fd) != data:
                raise ValueError('archive digest-name conflict')
            outcome = 'already-present'
        finally:
            os.unlink(temp, dir_fd=fd)
            temp = None
        os.fsync(fd)
        if _read_private_file(name, dir_fd=fd) != data:
            raise ValueError('archive byte verification failed')
        current = directory.stat()
        if ((current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino)
                or not _owner_only(current)):
            raise ValueError('archive directory changed during verification')
    finally:
        if temp is not None:
            # Remove only our own staging file; never a completed archive.
            try:
                os.unlink(temp, dir_fd=fd)
            except FileNotFoundError:
                pass
        os.close(fd)
    return {'schemaVersion': 1, 'kind': 'private-ledger-archive-receipt',
            'outcome': outcome, 'sha256': digest, 'sizeBytes': len(data),
            'reconciliation': checked.get('reconciliation'),
            'articleCount': checked.get('articleCount'),
            'publicationAuthorized': False, 'productionStorageVerified': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ledger', type=Path, required=True)
    p.add_argument('--archive-dir', type=Path, required=True)
    args = p.parse_args()
    try:
        result = archive_ledger(args.ledger, args.archive_dir)
    except (OSError, ValueError):
        # Do not print paths, untrusted contents or private exception text.
        print(json.dumps({'kind': 'private-ledger-archive-receipt',
                          'outcome': 'failed', 'publicationAuthorized': False}))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
