#!/usr/bin/env bash
# Own qualification glue. Third-party compilers remain external dependencies.
set -euo pipefail
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo_dir=${1:-/workspace/ZoeOS}
dependency_dir=${2:-$script_dir}
output_dir=${3:-$script_dir/zoe-draft-candidate}
writer_commit=9c21423559cd4dafebf4c4304f1b2dacdd9f7d31
umamo_sha=835fede75eea549e3eb96e271e62a73869daedc4d1f6ba2d7e8d822d38716a46
umamo_jar="$dependency_dir/umamo-linux-x64-0.4.0.jar"
test "$(git -C "$dependency_dir/moc3-writer" rev-parse HEAD)" = "$writer_commit"
test -z "$(git -C "$dependency_dir/moc3-writer" status --porcelain)"
test "$(sha256sum "$umamo_jar" | cut -d ' ' -f 1)" = "$umamo_sha"
python "$script_dir/build-zoe-draft.py" --repo "$repo_dir" --writer "$dependency_dir/moc3-writer" --out "$output_dir"
java --class-path "$umamo_jar" "$script_dir/UmamoConvert.java" \
  "$output_dir/zoe-front-draft-candidate.moc3" \
  "$output_dir/zoe-front-draft-candidate.cmo3" \
  "$output_dir/zoe-front-draft-roundtrip.moc3" \
  "$output_dir/textures.tsv"
printf '%s\n' 'Export rebuilt; rerun official Core qualification before publishing changed artifacts.'
