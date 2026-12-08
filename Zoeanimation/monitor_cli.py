"""Read-only JSON bridge for a native host monitoring one generation job."""
import argparse
import json
from pathlib import Path
import sys

from .job_progress import inspect_progress


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--journal-root', required=True, type=Path)
    parser.add_argument('--job-id', required=True)
    args = parser.parse_args(argv)
    try:
        snapshot = inspect_progress(args.journal_root, args.job_id)
    except (OSError, ValueError, TypeError):
        print('Invalid or inaccessible job journal', file=sys.stderr)
        return 2
    print(json.dumps({'schema_version': 1, 'scope': 'read_only_job_monitor',
                      'job': snapshot}, allow_nan=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
