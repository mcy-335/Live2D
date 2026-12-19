"""Verify the archived files with Python 3.8+ from an unmodified checkout."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
items = json.loads((root / 'manifest.json').read_text(encoding='utf8'))['files']
failed = []
for item in items:
    path = root / item['path']
    if (not path.is_file() or path.stat().st_size != item['bytes']
            or hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']):
        failed.append(item['path'])
if failed:
    raise SystemExit('Missing or mismatched files\n' + '\n'.join(failed))
print(f'OK {len(items)} files')
