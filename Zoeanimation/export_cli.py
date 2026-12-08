"""Trusted local Save As bridge, not an HTTP endpoint."""
import argparse
import json
from pathlib import Path
import re
import sqlite3
import sys

from .generation_queue import GenerationQueue
from .job_journal import _job_path
from .output_management import export_video


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--journal-root', required=True, type=Path)
    parser.add_argument('--job-id', required=True)
    parser.add_argument('--destination', required=True, type=Path)
    parser.add_argument('--expected-sha256', required=True)
    parser.add_argument('--approved', action='store_true')
    args = parser.parse_args(argv)
    try:
        _job_path(args.journal_root, args.job_id)
        database = args.journal_root / 'generation_queue.sqlite3'
        if (not args.approved or not re.fullmatch(r'[a-f0-9]{64}', args.expected_sha256)
                or database.is_symlink() or not database.is_file()):
            raise ValueError('Approved existing queue required')
        result = export_video(GenerationQueue(args.journal_root), args.job_id, args.destination,
                              approved=True, expected_sha256=args.expected_sha256)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        print('Export rejected or outcome uncertain; inspect selected destination.', file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
