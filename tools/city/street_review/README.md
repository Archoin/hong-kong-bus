# Hong Kong signage

The approved 16 standalone Godot scenes are in pieces/. See [the contact sheet](preview.jpg). Rebuilding writes to captures/atlas_kit and leaves these originals intact.

Open captures/atlas_kit/review.html for the 68 rendered views. Use Keep to select multiple signs. Save shortlist writes a JSON list with the corresponding IDs. The archive contains the 16 matching Godot scenes and a catalog. The atlas in docs/HONG_KONG_SIGN_ATLAS.html gives the photographic and research references. S numbers identify designs, while the numbered references in the catalog identify forms in the atlas.

## Rebuild

From the project root on macOS with Godot 4.6, system fonts and .venv-city installed, run

    sh tools/city/street_review/atlas.sh

The script generates a separate Godot project in captures/atlas_kit. The main game never loads this review project. atlas_kit.py generates shapes, mounts, type outlines, and relief layers. atlas.gd assembles the tubes into meshes by material, writes the scenes and renders them. gallery.py verifies every frame and creates the gallery and ZIP.

Use treatments.json to change the source row or typography for compatible templates. S02, S06 and S08 take vertical sign indices, ink hex values and serif or sans fonts. S09 adjusts spacing to the seafood fascia name. The pictorial and chain templates have purpose-built motifs. When changing them update the icon, mask or supplied logo as well as the text. Match a known chain via build.resolve_chain before choosing a treatment. References to brands in the gallery are fictional. The street is an illustrative assembly of those identities.

## Using scenes

Extract the desired SCN files into a separate Godot 4.6 test project. Units are metres. Sign graphics face +Z with the local origin around the face centre; Projecting signs (S01–S08) are double-sided with readable graphics on both +Z and -Z faces. Projecting brackets extend to the left. Width and height in the catalog are nominal design envelopes, not guaranteed mesh bounds. The backdrop shops and lighting environment belong to the renderer. Saved scenes merge primitives into a single multi-surface MeshInstance3D per sign with no per-sign OmniLight3D, using luminous HDR emissive materials (day views reduce emission to 8 percent).

## Geometry optimization

Luminous neon strokes and calligraphy outlines are baked onto floating 2D HDR emissive quads (`neon_*` / `neon2_*`) mounted on 3D cabinets, steel brackets and backing plates (Option 2: Fake 2D). This reduces the 16-sign kit from 86,528 triangles to 2,972 triangles total (~96.6% reduction, averaging 185 tris/sign) while eliminating sub-pixel tube aliasing at driving distance.

**Next candidate if Fake 2D falls short of the visual quality bar:** Option 4 — 2-Tier LOD using Godot `visibility_range` (reduced 3-sided 3D neon tubes for close-up hero distances `< 25 m`, swapping to the Fake 2D HDR emissive quads at `25–150 m`).

These are review meshes with no collision or LOD. For production, verify bearings, scale, projections, clearance and the real site first, and add distance culling or LODs as needed. No historical or current site is claimed to be reconstructed here.
