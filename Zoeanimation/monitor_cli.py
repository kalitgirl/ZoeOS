"""Read-only JSON bridge for a native host monitoring one generation job."""
import argparse
import json
from pathlib import Path
import sys
import sqlite3

from .job_progress import inspect_progress
from .queue_monitor import snapshot_queue


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--journal-root', required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--job-id')
    mode.add_argument('--queue', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.queue:
            response = snapshot_queue(args.journal_root)
        else:
            snapshot = inspect_progress(args.journal_root, args.job_id)
            response = {'schema_version': 1, 'scope': 'read_only_job_monitor', 'job': snapshot}
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        print('Invalid or inaccessible job journal', file=sys.stderr)
        return 2
    print(json.dumps(response, allow_nan=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
