#!/usr/bin/env python3
"""Validate the source tree and build deterministic plugin/source ZIPs."""
import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]

def check():
    manifest = json.loads((ROOT / 'plugin.json').read_text(encoding='utf-8'))
    if manifest['name'] != 'write-naturally' or not re.fullmatch(r'\d+\.\d+\.\d+', manifest['version']):
        raise ValueError('Invalid package identity/version')
    if manifest.get('$schema') != 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json':
        raise ValueError('Unexpected portable manifest schema')
    interface = manifest['extensions']['com.openai']['interface']
    for key in ('displayName', 'shortDescription', 'longDescription', 'developerName', 'category', 'defaultPrompt'):
        if not interface.get(key):
            raise ValueError(f'Missing interface field: {key}')
    if len(interface['shortDescription']) > 30:
        raise ValueError('Listing subtitle exceeds 30 characters')
    for key in ('apps', 'hooks', 'mcpServers', 'review'):
        if key in manifest or key in manifest['extensions']['com.openai']:
            raise ValueError(f'Unexpected executable/service component: {key}')
    skill = ROOT / 'skills/write-naturally/SKILL.md'
    text = skill.read_text(encoding='utf-8')
    if not text.startswith('---\nname: write-naturally\ndescription: ') or '\n---\n' not in text:
        raise ValueError('Invalid skill frontmatter')
    if 'TODO' in text or len(text.splitlines()) > 500:
        raise ValueError('Unfinished or oversized skill')
    marketplace = json.loads((ROOT / '.agents/plugins/marketplace.json').read_text())
    entry = marketplace['plugins'][0]
    if entry['source'] != {'source': 'local', 'path': './'} or entry['name'] != manifest['name']:
        raise ValueError('Marketplace must resolve to this package root')
    return manifest

def archive(path, files):
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(files):
            name = p.relative_to(ROOT).as_posix()
            if p.is_symlink() or '..' in Path(name).parts:
                raise ValueError('Unsafe archive entry')
            item = zipfile.ZipInfo(name, date_time=(2026, 12, 3, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            z.writestr(item, p.read_bytes())
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None or 'plugin.json' not in z.namelist():
            raise ValueError('Archive verification failed')
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    manifest = check()
    dist = ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    files = [p for p in ROOT.rglob('*') if p.is_file() and not any(part in {'.git', 'dist', '__pycache__'} for part in p.relative_to(ROOT).parts)]
    plugin_files = [p for p in files if p.relative_to(ROOT).parts[0] == 'skills' or p.name in {'plugin.json', 'LICENSE'}]
    records = []
    for kind, selection in [('plugin', plugin_files), ('source', files)]:
        target = dist / f"write-naturally-{kind}-{manifest['version']}.zip"
        digest = archive(target, selection)
        records.append(f'{digest}  {target.name}')
        print(f'{target}: {target.stat().st_size} bytes, {len(selection)} files')
    (dist / 'SHA256SUMS').write_text('\n'.join(records) + '\n')
    print('Local package checks passed. Portal scans and model behavior are not tested by this script.')

if __name__ == '__main__':
    main()
