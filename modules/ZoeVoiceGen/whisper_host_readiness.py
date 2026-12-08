"""Offline host inventory for RC58/59; no imports of model runtimes or downloads."""
import argparse
from importlib import metadata, util
import json
from pathlib import Path
import sys

PROFILES = {
    'native': {'whisper': 'openai-whisper', 'torch': 'torch', 'numpy': 'numpy'},
    'onnx': {'onnxruntime': 'onnxruntime', 'optimum': 'optimum',
             'transformers': 'transformers', 'numpy': 'numpy'},
}
ONNX_FILES = ('config.json', 'preprocessor_config.json', 'encoder_model.onnx', 'decoder_model.onnx')


def package(module, distribution):
    try:
        found = util.find_spec(module) is not None
    except (ImportError, ValueError):
        found = False
    try:
        version = metadata.version(distribution)
    except metadata.PackageNotFoundError:
        version = None
    return {'module_found': found, 'version': version}


def file_present(path):
    try:
        return not path.is_symlink() and path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def inventory(checkpoint=None, directory=None, manifest=None):
    results = {}
    for profile, packages in PROFILES.items():
        installed = {name: package(name, dist) for name, dist in packages.items()}
        if profile == 'onnx':
            try:
                installed['optimum-onnx'] = {'version': metadata.version('optimum-onnx')}
            except metadata.PackageNotFoundError:
                installed['optimum-onnx'] = {'version': None}
            root = Path(directory).expanduser() if directory else None
            assets = {'directory_configured': root is not None,
                      'manifest_present': bool(manifest and file_present(Path(manifest).expanduser())),
                      'required_files_present': bool(root and not root.is_symlink() and all(file_present(root / name) for name in ONNX_FILES))}
        else:
            path = Path(checkpoint).expanduser() if checkpoint else None
            assets = {'checkpoint_present': bool(path and path.suffix == '.pt' and file_present(path))}
        missing = [name for name, row in installed.items() if not row.get('version') or row.get('module_found') is False]
        results[profile] = {'packages': installed, 'missing_packages': missing, 'assets': assets,
                            'inventory_complete': not missing and all(assets.values())}
    return {'python': sys.version.split()[0], 'profiles': results, 'inference_executed': False,
            'asset_hashes_verified': False, 'production_ready': False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--checkpoint'); p.add_argument('--directory'); p.add_argument('--manifest')
    a = p.parse_args(argv)
    report = inventory(a.checkpoint, a.directory, a.manifest)
    print(json.dumps(report, indent=2))
    return 0 if all(row['inventory_complete'] for row in report['profiles'].values()) else 3


if __name__ == '__main__':
    raise SystemExit(main())
