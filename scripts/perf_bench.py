#!/usr/bin/env python3
"""Measure cold-start boot -> ready for Xiaofan PDF Editor sources.

Example:
    python3 scripts/perf_bench.py --runs 3
    python3 scripts/perf_bench.py --runs 3 --baseline ../perf-baseline-editor

Every sample runs a separate process in a temporary HOME/profile with
QT_QPA_PLATFORM=offscreen, XF_TIMING=1 and --safe-mode (empty settings), then
reads the ``ready`` line written by startup_health.  The process is terminated
as soon as ready is reached.  See docs/PERFORMANCE.md for the full method.
"""
import argparse
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def _ready_ms(home):
    timing = (Path(home) / 'Library' / 'Application Support' / 'XiaofanPDF-OSS'
              / 'Diagnostics' / '1.9.0-x86_64.timing')
    if not timing.exists():
        return None
    vals = []
    for line in timing.read_text(encoding='utf-8', errors='ignore').splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == 'ready' and parts[1].endswith('ms'):
            try:
                vals.append(int(parts[1][:-2]))
            except ValueError:
                pass
    return vals[-1] if vals else None


def startup(editor, python, runs, timeout):
    results = []
    for i in range(runs):
        home = tempfile.mkdtemp(prefix='xf-startup-')
        env = os.environ.copy()
        env.update(HOME=home, QT_QPA_PLATFORM='offscreen',
                   XF_TIMING='1', XF_TEST_LANG='zh', PYTHONUNBUFFERED='1')
        proc = subprocess.Popen(
            [str(python), 'app.py', '--safe-mode'], cwd=str(editor), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + timeout
        ms = None
        try:
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                ms = _ready_ms(home)
                if ms is not None:
                    break
                time.sleep(0.03)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            shutil.rmtree(home, ignore_errors=True)
        results.append(ms)
        print('startup run %d: %s ms' % (i + 1, ms if ms is not None else 'FAILED'),
              flush=True)
    good = [x for x in results if x is not None]
    if not good:
        raise SystemExit('no successful startup samples')
    return results, statistics.median(good)


def main():
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--editor', default=str(root / 'editor'),
                    help='editor source directory (default: ../editor from this script)')
    ap.add_argument('--python', default=str(root / 'python' / 'bin' / 'python3.12'))
    ap.add_argument('--runs', type=int, default=3)
    ap.add_argument('--timeout', type=float, default=40.0)
    ap.add_argument('--baseline', help='optional older editor source directory to compare')
    args = ap.parse_args()
    if not Path(args.editor, 'app.py').is_file():
        raise SystemExit('editor not found: ' + args.editor)

    results, median = startup(args.editor, args.python, args.runs, args.timeout)
    print('new median: %.0f ms over %d runs' % (median, args.runs))
    if args.baseline:
        old, old_median = startup(args.baseline, args.python, args.runs, args.timeout)
        print('baseline median: %.0f ms' % old_median)
        print('change: %+.1f%%' % ((median / old_median - 1) * 100))
    return 0


if __name__ == '__main__':
    sys.exit(main())
