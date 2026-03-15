from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DATA_LIVE = ROOT / 'data_live'
ROUTES_DIR = ROOT / 'app' / 'routes'

PREFIX_RE = re.compile(r"^(\w+)\s*=\s*APIRouter\(prefix=['\"]([^'\"]+)['\"]", re.MULTILINE)
DECORATOR_RE = re.compile(r"@(\w+)\.(get|post|put|patch|delete)\(['\"]([^'\"]+)['\"]")


def parse_route_source(project_root: Path) -> dict:
    routes_dir = project_root / 'core' / 'app' / 'routes' if (project_root / 'core').exists() else project_root / 'app' / 'routes'
    records = []
    files = sorted(routes_dir.glob('*.py'))
    for file in files:
        text = file.read_text(encoding='utf-8')
        prefixes = {name: prefix for name, prefix in PREFIX_RE.findall(text)}
        for router_name, method, path in DECORATOR_RE.findall(text):
            prefix = prefixes.get(router_name, '')
            full_path = f"{prefix}{path}".replace('//', '/')
            records.append({'path': full_path, 'method': method.upper(), 'router': router_name, 'file': file.name})
    records = sorted(records, key=lambda r: (r['path'], r['method']))
    files_payload = {
        'python_files': len(list((project_root / ('core' if (project_root / 'core').exists() else '.')).rglob('*.py'))),
        'js_files': len(list(project_root.rglob('*.js'))),
        'html_files': len(list(project_root.rglob('*.html'))),
        'test_files': len(list(project_root.rglob('test_*.py'))),
    }
    summary = {
        'total_routes': len(records),
        'public_routes': sum(1 for r in records if r['path'].startswith('/api/public') or r['path'].startswith('/api/tracking')),
        'mobile_routes': sum(1 for r in records if r['path'].startswith('/api/mobile') or r['path'].startswith('/api/driver') or r['path'].startswith('/api/customer')),
        'auth_routes': sum(1 for r in records if r['path'].startswith('/api/auth')),
        'admin_routes': sum(1 for r in records if r['path'].startswith('/api/admin')),
    }
    return {'ok': True, 'summary': summary, 'routes': records, 'files': files_payload}


def compare_manifests(current: dict, baseline: dict) -> dict:
    current_set = {(r['method'], r['path']) for r in current.get('routes', [])}
    baseline_set = {(r['method'], r['path']) for r in baseline.get('routes', [])}
    added = sorted(current_set - baseline_set)
    removed = sorted(baseline_set - current_set)
    retained = len(current_set & baseline_set)
    baseline_count = len(baseline_set)
    retention_pct = round((retained / baseline_count) * 100, 1) if baseline_count else 100.0
    return {
        'ok': True,
        'baseline': baseline.get('summary', {}),
        'current': current.get('summary', {}),
        'summary': {
            'routes_added_count': len(added),
            'routes_removed_count': len(removed),
            'routes_retained_count': retained,
            'baseline_routes_count': baseline_count,
            'current_routes_count': len(current_set),
            'route_retention_pct': retention_pct,
            'files_current': current.get('files', {}),
            'files_baseline': baseline.get('files', {}),
        },
        'routes_added': [{'method': m, 'path': p} for m, p in added[:200]],
        'routes_removed': [{'method': m, 'path': p} for m, p in removed[:200]],
    }


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')


def baseline_from_zip(zip_path: Path) -> dict:
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(tmp_path)
        return parse_route_source(tmp_path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline-zip', default='')
    args = parser.parse_args()

    current_manifest = parse_route_source(ROOT.parent)
    write_json(DATA_LIVE / 'release_manifest.json', current_manifest)

    if args.baseline_zip:
        baseline_manifest = baseline_from_zip(Path(args.baseline_zip))
        write_json(DATA_LIVE / 'release_baseline_manifest.json', baseline_manifest)
        diff = compare_manifests(current_manifest, baseline_manifest)
        write_json(DATA_LIVE / 'release_diff.json', diff)
    elif not (DATA_LIVE / 'release_diff.json').exists():
        write_json(DATA_LIVE / 'release_diff.json', {'ok': False, 'summary': {}, 'routes_added': [], 'routes_removed': []})


if __name__ == '__main__':
    main()
