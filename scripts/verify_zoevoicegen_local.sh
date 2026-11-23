#!/usr/bin/env bash
# ZoeOS local-first verification. No GitHub Actions, external API or cloud runner.
set -Eeuo pipefail
export PYTHONDONTWRITEBYTECODE=1
export PYTHONNOUSERSITE=1
export LC_ALL=C
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [[ "$(git rev-parse --show-toplevel 2>/dev/null || true)" != "$ROOT" ]]; then
  echo "ERROR: Run inside a local ZoeOS git checkout." >&2
  exit 2
fi
if ! command -v python3 >/dev/null; then
  echo "ERROR: Python 3 is required locally." >&2
  exit 2
fi
if ! command -v node >/dev/null; then
  echo "ERROR: Node.js is required locally." >&2
  exit 2
fi
if ! command -v shasum >/dev/null && ! command -v sha256sum >/dev/null; then
  echo "ERROR: A local SHA-256 utility is required." >&2
  exit 2
fi
GIT_REPORT_PATH="$(git rev-parse --git-path zoe-local-verification)"
OUT="$(cd "$(dirname "$GIT_REPORT_PATH")" && pwd)/$(basename "$GIT_REPORT_PATH")"
mkdir -p "$OUT"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
REPORT="$OUT/$STAMP-${BASHPID}"
mkdir -p "$REPORT"
echo "commit=$(git rev-parse HEAD)" > "$REPORT/metadata.txt"
echo "branch=$(git branch --show-current)" >> "$REPORT/metadata.txt"
echo "timestamp_utc=$STAMP" >> "$REPORT/metadata.txt"
git status --porcelain=v1 > "$REPORT/worktree-status.txt"
if [[ -s "$REPORT/worktree-status.txt" ]]; then
  echo "WARNING: Uncommitted local changes; verification is not a clean commit receipt." >&2
fi
status=0
echo "Running local Python ZoeVoiceGen contracts..."
python3 -m unittest discover -s tests -p 'test_zoevoicegen_studio*.py' -v > "$REPORT/python.log" 2>&1 || status=1
echo "Running local Node voice playback contracts..."
node --test tests/voice_output_selected_profile.test.cjs > "$REPORT/node.log" 2>&1 || status=1
if command -v sha256sum >/dev/null; then
  (cd "$REPORT" && sha256sum metadata.txt worktree-status.txt python.log node.log > SHA256SUMS.txt)
else
  (cd "$REPORT" && shasum -a 256 metadata.txt worktree-status.txt python.log node.log > SHA256SUMS.txt)
fi
printf 'status=%s\n' "$([[ $status -eq 0 ]] && echo PASS || echo FAIL)" > "$REPORT/result.txt"
echo "Local verification: $([[ $status -eq 0 ]] && echo PASS || echo FAIL)"
echo "Evidence: $REPORT"
echo "No files were uploaded to GitHub or any external service."
exit "$status"
