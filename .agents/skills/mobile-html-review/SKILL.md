---
name: mobile-html-review
description: >-
  Publish visual HTML design reports, Blender mockups, and screenshot reviews so
  they can be viewed natively inside the Antigravity Mobile app. Use whenever
  creating an HTML review/report page that the user may inspect from Antigravity
  Mobile, or when asked to make an existing HTML report or visual comparison
  viewable on mobile.
---

# Mobile-Native HTML Review Workflow

Workspace `file://` HTML links (such as `docs/*.html`) and unforwarded
`http://localhost:<port>` servers are frequently unavailable or awkward on
**Antigravity Mobile**. Whenever you produce a visual HTML report, pair it with
a **User-Facing Markdown Artifact** containing copied, mobile-sized images and
swipeable carousels so the user can inspect everything natively on their phone.

## Procedure

### 1. Keep the Desktop HTML Report (if requested)
Generate or keep the full self-contained HTML report in the workspace (e.g.
`docs/<REPORT_NAME>.html`) with any desktop-only features (interactive WebGL,
wide multi-column tables, local `.blend`/`.glb` references).

### 2. Copy & Optimize Images into the Artifact Directory
Antigravity artifacts can **only** embed images stored inside the active
conversation's artifact directory (`<appDataDir>/brain/<conversation-id>/`).

Run the helper script [prepare_mobile_images.py](./scripts/prepare_mobile_images.py)
to convert and resize source renders/screenshots into fast-loading JPEGs inside
`<artifact_dir>/img/`:

```bash
python3 .agents/skills/mobile-html-review/scripts/prepare_mobile_images.py \
  --src <source_images_dir> \
  --dst "<artifact_dir>/img" \
  --max-width 1200 \
  --quality 86
```

- Pass `--glob "*.png"` (default: `*.png,*.jpg,*.jpeg,*.webp`) or explicit
  filenames if you only want a curated subset.
- Never embed paths pointing outside `<artifact_dir>`.

### 3. Publish a User-Facing Markdown Artifact with Carousels
Use `write_file` (never a shell/Python script, which skips `ArtifactMetadata`)
to create `<artifact_dir>/<report_slug>.md` with:

```json
"ArtifactMetadata": {
  "UserFacing": true,
  "RequestFeedback": false,
  "Summary": "Mobile-native visual review of <topic> with swipeable render carousels and design comparisons."
}
```

Structure the artifact for effortless single-hand phone triage:
- **Top Note (`> [!NOTE]`):** Link to the full desktop HTML report for when the
  user is back on their computer.
- **Swipeable Carousels:** Group multi-angle views (e.g. Front Day / Rear Day /
  Night Glow), before/after comparisons, or variant sets using four-backtick
  carousel blocks:

````markdown
````carousel
![Variant A — Front 3/4 Day](/absolute/path/to/<artifact_dir>/img/a_front.jpg)
<!-- slide -->
![Variant A — Rear 3/4 Day](/absolute/path/to/<artifact_dir>/img/a_rear.jpg)
<!-- slide -->
![Variant A — Night Glow](/absolute/path/to/<artifact_dir>/img/a_night.jpg)
````
````

- **Always use absolute paths** (`![caption](/Users/.../brain/<id>/img/foo.jpg)`)
  for every embedded image.
- **Compact specs:** Put dimensions, triangle counts, or metrics in a single
  short line above each carousel rather than wide multi-column tables.
- **Clear sign-off list:** End with 3–5 numbered decisions so the user can reply
  quickly from mobile.

### 4. Validate Before Replying
Verify every embedded image path in `<artifact_dir>/<report_slug>.md` exists on
disk inside `<artifact_dir>/`:

```bash
python3 -c '
import re, pathlib, sys
p = pathlib.Path(sys.argv[1])
imgs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", p.read_text())
missing = [i for i in imgs if not pathlib.Path(i).is_file()]
print(f"Checked {len(imgs)} embedded images; missing: {len(missing)}")
assert imgs and not missing, f"Missing: {missing}"
' "<artifact_dir>/<report_slug>.md"
```

### 5. Reply Concisely
- Point the user directly to the artifact link (`[report_slug.md](file:///...)`)
  and mention the desktop HTML report path as secondary.
- Do **not** re-summarize the entire artifact in the chat message; highlight only
  the key decisions needed.
- Do **not** leave a temporary `http.server` daemon running unless the user
  explicitly asked for one.
