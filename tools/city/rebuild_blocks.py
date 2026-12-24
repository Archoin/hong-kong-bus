"""Build many blocks as a trial, several at once, and say which ones differ from the game's files.

    python tools/city/rebuild_blocks.py <folder> [block ...] [--jobs N] [--check changed|all|none] [--apply]

Without names: every block in the game. Each trial goes to <folder>/<block>/. After a change to build_shells.py this shows what the change does
to the whole city. --check runs check_shells.py on the trials that differ (default), on all, or on none. --apply builds the blocks that differ
into the game afterwards; then run the importer, assemble_city.gd and build_city.gd."""
import argparse
import filecmp
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1] / "assets/city/blocks"
ENV = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "VECLIB_MAXIMUM_THREADS": "1"}      # one core per block


def run(tool, *args):
    return subprocess.run([sys.executable, str(HERE / tool), *map(str, args)], capture_output=True, text=True, env=ENV)


def one(block, folder, check):
    out = folder / block
    out.mkdir(parents=True, exist_ok=True)
    built = run("build_shells.py", block, "--out", out)
    if built.returncode:
        return block, ["BUILD FAILED"], (built.stderr.strip().splitlines() or ["?"])[-1:]
    differs = [what for what, name in (("shape", f"{block}.glb"), ("collision", f"{block}_collision.json"))
               if not (GAME / name).exists() or not filecmp.cmp(out / name, GAME / name, shallow=False)]
    if check == "none" or check == "changed" and not differs:
        return block, differs, None
    report = run("check_shells.py", block, "--dir", out)
    (out / "check.txt").write_text(report.stdout + report.stderr)
    lines = [v for v in report.stdout.splitlines() if v.startswith("FAIL")]
    return block, differs, lines if "RESULT:" in report.stdout else ["the check itself broke, see check.txt"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("blocks", nargs="*")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4) * 2 // 3))
    ap.add_argument("--check", choices=("changed", "all", "none"), default="changed")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    blocks = a.blocks or [p.stem for p in sorted(GAME.glob("block_*.glb"), key=lambda p: -p.stat().st_size)]      # the big ones first
    start, changed, bad = time.time(), [], 0
    with ThreadPoolExecutor(a.jobs) as pool:
        for k, (block, differs, fails) in enumerate(pool.map(lambda b: one(b, a.folder, a.check), blocks), 1):
            if differs or fails:
                print(f"[{k}/{len(blocks)}] {block}: {' and '.join(differs) + ' differ' if differs else 'same as the game'}", *(fails or []), sep="\n      ", flush=True)
            if "BUILD FAILED" not in differs and differs:
                changed.append(block)
            bad += bool(fails)
    print(f"{len(blocks)} blocks in {time.time() - start:.0f} s; {len(changed)} differ from the game; {bad} with a failed line: {' '.join(changed)}")
    if a.apply:
        with ThreadPoolExecutor(a.jobs) as pool:
            for block, r in zip(changed, pool.map(lambda b: run("build_shells.py", b), changed)):
                print(r.stdout.strip().splitlines()[-1] if r.returncode == 0 else f"{block}: BUILD FAILED\n{r.stderr}")


if __name__ == "__main__":
    main()
