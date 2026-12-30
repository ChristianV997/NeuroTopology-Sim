"""Offline import preflight for the topology benchmark's targeted tests.

Each backend is imported in a separate process so a broken native extension
cannot contaminate the next probe. This checks imports, not scientific validity.
"""
import argparse
import json
import subprocess
import sys

BACKENDS = ('numpy', 'pytest', 'sklearn', 'ripser')


def inspect_environment(*, run=subprocess.run):
    results = {}
    for name in BACKENDS:
        try:
            proc = run([sys.executable, '-B', '-c', f'import {name}'],
                       capture_output=True, text=True, timeout=30, check=False)
            missing = f"ModuleNotFoundError: No module named '{name}'" in (proc.stderr or '')
            results[name] = {'status': 'available' if proc.returncode == 0 else 'missing' if missing else 'broken',
                             'exit_code': proc.returncode,
                             'detail': proc.stderr[-1000:] if proc.returncode else ''}
        except (OSError, subprocess.TimeoutExpired) as exc:
            results[name] = {'status': 'unresolved', 'detail': str(exc)}
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    results = inspect_environment()
    ready = all(item['status'] == 'available' for item in results.values())
    print(json.dumps({'backends': results, 'ready': ready, 'scientific_pass': False}, indent=2))
    return 0 if ready else 1


if __name__ == '__main__':
    raise SystemExit(main())
