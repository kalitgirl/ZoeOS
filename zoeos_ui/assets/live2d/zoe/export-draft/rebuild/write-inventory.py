"""Hash generated model data and original texture copies; no artwork changes."""
import argparse
import hashlib
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('directory', type=Path)
args = parser.parse_args()
root = args.directory.resolve()
files = []
for path in sorted(root.rglob('*')):
    if not path.is_file() or path.name in {'inventory.json', 'SHA256SUMS.txt', 'textures.tsv'}:
        continue
    data = path.read_bytes()
    files.append({'path': path.relative_to(root).as_posix(), 'bytes': len(data),
                  'sha256': hashlib.sha256(data).hexdigest()})
(root / 'inventory.json').write_text(json.dumps({'files': files}, indent=2) + '\n')
(root / 'SHA256SUMS.txt').write_text(''.join(f"{item['sha256']}  {item['path']}\n" for item in files))
print(f'Inventoried {len(files)} files')
