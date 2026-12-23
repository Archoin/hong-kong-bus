# Ground materials

How roads, pavements, stairs and open land get their material, and what each choice rests on. Made 2026-12-23, replacing the scanned and stained textures. The style rule is section 3 of the [art style guide](ART_STYLE_GUIDE.md): clean surfaces, tidy joints, no grime.

Everything is drawn by [pbr_surface.gdshader](../assets/shaders/pbr_surface.gdshader) from flat colours and joints. No photo or scan is used. Which material lies where comes from three pictures made by [surface_map.py](../tools/city/surface_map.py) from the Highways Department pavement polygons.

## References

| Source | Date | What it supports |
|---|---|---|
| Highways Department pavement polygons, through CSDI (`tools/source/city/csdi/hyd_pavement_polygons_city.geojson`) | current set | Which surface every road and pavement has |
| [GIS Specifications for Engineering Surveys, version 3.0](https://www.hyd.gov.hk/en/technical_references/technical_document/GIS_Specifications/GIS_Specifications_of_HyD_version_3.pdf), section 3.6.5 | read 2026-12-23 | The meaning of the codes: flexible, rigid, clay, concrete, recycled concrete, granite, artificial granite |
| [Standard drawing H 5114C](https://www.hyd.gov.hk/en/technical_references/standard_drawings/hyd_standard_drawings/doc/section_5/pdf/h5114c.pdf) | September 2022 | Block 200 x 100 mm; slabs 200 x 200, 200 x 300, 300 x 300 mm; stretcher and herringbone bonds; common colours grey, brown and red |
| [Guidance note RD/GN/044D](https://www.hyd.gov.hk/en/technical_references/technical_document/guidance_notes/pdf/gn044d.pdf), plates 4.3, 4.5 and 4.9 | read 2026-12-23 | The look of red blocks in stretcher bond along a pale kerb; pale grey granite slabs; clay was "widely used on footways in the past" |
| Street photographs by kaartcam on Mapillary, Des Voeux Road West and Queen's Road West, CC BY-SA 4.0 | 11 April 2017 | Dark grey smooth asphalt; red and buff brick-size paving; pale concrete slabs; pale kerb |
| Night photograph by avikdor on Mapillary, CC BY-SA 4.0 | 28 September 2016 | Warm orange reflections on the road at night |

The photographs are over nine years old: usable, not good, by the owner's rule. Nothing was measured from them and none is stored in the project.

## What lies where

Areas are the level 0 polygons in the map.

| Surface | Area | Drawn as |
|---|---|---|
| Asphalt road | 852,000 m2 | Dark grey, faint even grain close up |
| Concrete road | 341,000 m2 | Lighter warm grey, plain |
| Clay brick pavement | 228,000 m2 | Red blocks 200 x 100 mm, stretcher bond, courses across the pavement |
| Cast concrete pavement | 187,000 m2 | Plain pale grey |
| Concrete block pavement | 90,000 m2 | Grey blocks 200 x 100 mm |
| Granite pavement | 8,000 m2 | Pale slabs 600 x 300 mm |
| Artificial granite pavement | 3,000 m2 | Pale slabs 300 x 300 mm |

Kerbs, stairs and retaining walls are plain stone or concrete colours. Open land is plain concrete; slopes are planted.

## Uncertain

- **Colour of each pavement.** The map gives the material, not the colour. All clay is drawn red and all concrete blocks grey. Real pavements also use buff, brown and mixed patterns.
- **Bond and size.** The drawing lists what is allowed, not what was laid at an address. Stretcher bond was chosen from plate 4.5. The granite size is inside the guidance note's range of 100 to 600 mm.
- **Planted slopes** are a rule, not a survey: slopes of 8 to 50 degrees at least 3 m wide are green. Some real ones are sprayed concrete, and some flat land is grass.
- **Concrete road joints** are not drawn; no reference for their spacing was found.

## Creative departures

- Two calm greens for all planting.
- Every unit of paving differs a little in shade, 3 to 7 percent, so that a pavement does not look printed.
- Rain wets every surface evenly. There are no puddles.
