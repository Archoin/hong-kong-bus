"""Compile a local comparison from two matching drive.gd film runs."""

from pathlib import Path
import json
import re
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "captures/pilot"
REF = ROOT / "captures/facade_review/bonham_winglok/gsv_ref"
DOC = (ROOT / "docs/BONHAM_WING_LOK.md").read_text()
SHOTS = [
    ("127 · Gate and convenience store", "65-500", "BDE", 6),
    ("123–121 · Hardware and books", "70-500", "BDE", 26),
    ("119–117 · Narrow shops", "71-500", "BDE", 36),
    ("115–113 · Shutters", "72-500", "BDE", 48),
    ("111 · Folded silver panels", "63-500", "BDW", 42),
    ("105–107 · Tea display", "lam", "BDE", 70),
    ("99 · Recessed lobby", "66-500", "BDW", 15),
    ("97 · End of surveyed wall", "68-500", "BDW", 5),
    ("Western corner · Coffee shop", "coffee", "WDW", 103),
    ("139–145 · Mixed frontages", "41-960", "WDE", 38),
    ("135–137 · Herbs and ginseng", "45-960", "WDE", 58),
    ("121–125 · Nest and tonic shops", "40-960", "WDE", 89),
]


def film():
    # Use 24 fps from consecutive frames. Archive both directions for QA.
    args = ["ffmpeg", "-loglevel", "error", "-y"]
    for shot in ("BDE", "WDW", "BNW", "WNE"):
        args += ["-framerate", "24", "-i", str(OUT / "street" / (shot + "_%03d.jpg"))]
    subprocess.run(
        args
        + [
            "-filter_complex",
            "[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "16",
            "-movflags",
            "+faststart",
            str(OUT / "streets.mp4"),
        ],
        check=True,
    )


def check(folder):
    rows = json.loads((OUT / folder / "stats.json").read_text())
    assert len(rows) == 8
    for name, *_ in rows:
        assert all(
            (OUT / folder / f"{name}_{i:03}.jpg").stat().st_size > 10000
            for i in range(120)
        )
    return rows


def report():
    old, new = check("base"), check("street")
    assert [r[0] for r in old] == [r[0] for r in new]
    rows = ""
    for a, b in zip(old, new):
        rows += f"<tr><td>{a[0]}</td><td>{a[1]:.2f} → {b[1]:.2f}</td><td>{a[2]:.0f} → {b[2]:.0f}</td><td>{(b[5]-a[5])/2**20:+.1f}</td></tr>"
    print(
        "Average frame ms",
        *[round(statistics.mean(r[1] for r in run), 2) for run in (old, new)],
    )
    shots = []
    for title, ref, shot, i in SHOTS:
        link, note = re.search(
            r"\[" + re.escape(ref) + r"\.jpg\]\(([^\n]+?)\) · (.*)", DOC
        ).groups()
        path = REF / (ref + ".jpg")
        shots.append(
            dict(
                title=title,
                ref=(
                    "../facade_review/bonham_winglok/gsv_ref/" + path.name
                    if path.exists()
                    else ""
                ),
                url=link,
                note=note,
                shot=shot,
                i=i,
            )
        )
    template = Path(__file__).with_name("review_pilot.html").read_text()
    (OUT / "review.html").write_text(
        template.replace("/*SHOTS*/", json.dumps(shots, ensure_ascii=False)).replace(
            "<!--ROWS-->", rows
        )
    )
    film()


if __name__ == "__main__":
    report()
