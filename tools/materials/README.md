# Material library

One table for all buildings: [materials.csv](materials.csv). It says how sandstone, window glass, parquet or gilding should look in the web viewer. The same material then looks right in every house, and each house keeps its own stone.

## The table

One row is one material as a person sees it. Open the file in Excel or a text editor.

| Column | Meaning |
|---|---|
| **Id** | Never changes, for example `stone.sandstone.green-grey` |
| **Category**, **IFC name** | Words for the BIM data (A121) and a neutral name for the IFC |
| **Colour**, **Darkest**, **Lightest** | Usual colour and its limits. "any" means: free colour, as for paint, wallpaper or textiles |
| **Hue** | `near`: the tone must stay close to the usual colour. `any`: only the brightness counts |
| **Brightness** | Linear value: 0 is black, 1 is white. Fresh white paint is about 0.80 |
| **Roughness**, **Metalness**, **Opacity** | Usual value, least, most. Roughness 0 is a mirror, 1 is matt |
| **Pattern**, **Real size**, **Pixels per metre** | What the texture shows, in real sizes, and how fine it is |
| **Basis** | Where the values come from; see the end of this page |

**Bare metal** has metalness: gilding, brass, bronze, silver, steel, mirrors. Old copper, zinc, lead and painted iron have a skin of oxide or paint. They look like stone or paint, so their metalness is 0.

## Use it for a building

1. Find a material: `py tools/materials/materials.py parquet` (English or German words).
2. Take the colour from a photograph in neutral light. It should lie inside the range.
3. Write each material into the building's `work/build/material_map.csv`: **Name** and **Material id**. Fill Colour, Roughness, Metalness or Opacity only when the building needs its own value.
4. Outside the range? Write the **Reason**, best with the number of the photograph.
5. Check the web files: `py tools/model-checks/materials_check.py building.glb surroundings.glb bim.json`

A value inside the range stays as it is. A value outside becomes the usual value, unless the map gives its own.

## Use it in a script

```python
import materials                                  # folder tools/materials on the path
lib, names = materials.Library(), materials.read_map('work/build/material_map.csv')
lib.get('glass.window')['Opacity']                # 0.22
lib.apply(gltf['materials'], names, mean)         # writes the values and extras.materialId; returns what a person must do
```

Call `apply` after the textures are on the materials, because the colour is the key for the textures. `mean(material)` gives the mean colour of its picture: `materials.picture(data)[0]`.

The library holds no pictures. Textures are drawn by the building's own script.

## Change it

Ids stay. Add a row only for a material that a person would call by another name. Then run `py tools/materials/materials.py` and `py tests/materials_test.py`.

## Sources of the values

| Name in the column Basis | Source | Terms |
|---|---|---|
| table 1 | [Reflecting factors of materials](https://www.engineeringtoolbox.com/light-material-reflecting-factor-d_1842.html), Engineering ToolBox | Single values cited |
| table 2 | [Physically Based](https://physicallybased.info/), measured values for rendering | CC0 1.0 |
| table 3 | [Reflectance of finishes](https://decrolux.com.au/learning-centre/2018/approximate-reflectance-values-of-typical-building-finishes), Decrolux | Single values cited |
| photograph, model | Our own buildings, compared with photographs. "Accepted": the owner looked at it and liked it | Own work |

The ranges are wider than the tables, because old surfaces are dirty, worn or repainted. They were also fitted to our six buildings. They are a guide for the look, not a measurement.
