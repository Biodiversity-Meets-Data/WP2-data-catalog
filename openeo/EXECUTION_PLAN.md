# Execution plan: STAC conversion refactoring

Tracks the refactoring of `src/` (`parser_interface.py`, `misc/soilgrids/parser.py`, `misc/bio_oracle/parser.py`).
The goal is to move everything the two parsers have in common into `ParserInterface`, so that each parser only describes its datasource.

Status legend: ✅ done · ⬜ to do · ⏸ waiting on a decision

Last updated: 2026-12-14, after commit `bcb864f` ("ai refactoring, step 3") and the uncommitted step 4.

## Summary

| # | Step | Status | Commit |
|---|---|---|---|
| 0.1 | Bug fixes from the first review | ✅ | `434e9df`, `029d388` |
| 0.2 | `build_collection()` in the base class | ✅ | `029d388` |
| 0.3 | Default `manage_arguments()`, ABCMeta leftovers removed (A1) | ✅ | `a643273` |
| 0.4 | `save()`: normalize, `validate_all`, then write (A2) | ✅ | `a643273` |
| 0.5 | `finalize_item()`: via links and validation for every item (A3) | ✅ | `a643273` |
| 0.6 | Empty provider url → `None` (`extraction_eml.py`) | ✅ | `029d388` |
| 0.7 | `sys.exit(1)` in the entry point | ✅ | `a643273` |
| 1 | Class attributes `DATASET_UUID`, `CATALOG_ID`, `PROJ_CODE`, `SOURCE_URLS` (B) + dead code removed | ✅ | `e9c5d19` |
| 2 | STAC licence field: `to_stac_license()` | ✅ | `4d136a9` |
| 3 | Reproducible keyword order | ✅ | `bcb864f` |
| 4 | `load_context()` / `DatasetContext` (C) | ✅ | uncommitted |
| 5 | Shared `convert()` template with hooks (E) | ⬜ | |
| 6 | `Utils.add_data_asset()` (F) | ⬜ | |
| 7 | Remove the wrapper dicts, `make_id()` (D) | ⏸ | |
| 8 | Small clean-ups | ⬜ | |
| 9 | Update the documentation | ⬜ | |

Recommended order for the remaining steps: 5 → 6 → 7 → 8 → 9.

- Step 2 came first because Bio-Oracle couldn't be written until it was done, so later steps couldn't be checked on Bio-Oracle output.
- Step 3 came next because it makes the output reproducible, so every later step can be checked with a plain `diff`.

---

## Done

### 0.1 Bug fixes from the first review ✅
- Bio-Oracle wrote `soilgrids:variable`. The key is now `VARIABLE_KEY = args.type + ":variable"`.
- `unit: []` written when an attribute had no unit. The `unit` property is now only set when non-empty.
- Bio-Oracle passed `catalog_id` as the dataset id.
- `test_geonetwork.py` used a removed query type and had no `Accept` header.
- Removed `QueryTypes` (`src/misc/query_types.py`), which was no longer used.

### 0.2 `build_collection()` ✅
One base-class call does all of these:
- title and description;
- licence and the `rel=license` link;
- extent, keywords, providers and extra fields;
- `via` links;
- `add_items`.

### 0.3 Default `manage_arguments()` (A1) ✅
`manage_arguments()` is no longer abstract: the base class has a documented no-op default, and both `pass` overrides are gone. `ABCMeta` / `__metaclass__` (Python 2 syntax) were removed.

### 0.4 `save()` (A2) ✅
`normalize_hrefs` → `validate_all()` (logs the item count) → `save(SELF_CONTAINED)`. Nothing is written if validation fails.

### 0.5 `finalize_item()` (A3) ✅
Every item gets its `via` links (`create_links()`: `SOURCE_URLS` + GeoNetwork record) and is validated when it's built. `create_links` and the `item.validate()` call were removed from `soilgrids/utils.py`.

### 0.6 Provider url ✅
`extract_person` writes `None` instead of `[]` for a missing email / userId, so the field is omitted.

### 0.7 Exit codes ✅
`except Exception` ends with `sys.exit(1)`. The exit codes are now:
- 0: success;
- 1: any exception;
- 2: argparse error.

### 1. Class attributes (B) ✅ `e9c5d19`
- Each parser declares `DATASET_UUID`, `CATALOG_ID`, `PROJ_CODE` and `SOURCE_URLS`, plus `BBOX_CRS` for SoilGrids. The subclass `__init__` methods are gone.
- `ParserInterface.__init__(arguments)` raises `TypeError` if `DATASET_UUID` or `CATALOG_ID` is missing.
- `query_dataset()`, `create_catalog()` and `get_extra_fields(dataset)` read the class attributes.
- SoilGrids computes `extra_fields` once, before the resolution loop.
- Deleted `steps()` and the stubs `create_keywords`, `create_license`, `create_items`, `get_attributes`.
- Checked:
  - SoilGrids subset output is identical to before, apart from the keyword order (step 3);
  - Bio-Oracle still fails on the licence (step 2);
  - the missing-attribute check raises `TypeError`.

### 2. STAC licence field: `to_stac_license()` ✅ `4d136a9`

**Why:** the Bio-Oracle GeoNetwork licence is `GNU General Public License`. The STAC `license` field must match `^[\w\-.+]+$` (an SPDX id or `other`), so `save()` rejected the collection and nothing was written (exit 1). The GeoNetwork record is not modified: only the value written into the STAC field changes.

**Change** (`parser_interface.py`):
- module constant `STAC_LICENSE_PATTERN = re.compile(r"[\w\-.+]+")`, the pattern of the STAC 1.1 collection schema;
- `to_stac_license(license_name)` (static): returns the name if it matches, otherwise logs an info message and returns `"other"`;
- `build_collection` passes `license=self.to_stac_license(license_name)`. The `rel=license` link still has `title=license_name` and `href=license_url`, so the original name and URL are kept.

**Result:**

| Source | `license` | license link |
|---|---|---|
| SoilGrids | `CC-BY-4.0` (unchanged) | title `CC-BY-4.0` |
| Bio-Oracle | `other` | title `GNU General Public License`, href `https://www.gnu.org/licenses/gpl-3.0.en.html` |

**Checked:**
- `to_stac_license`: `CC-BY-4.0` and `GPL-3.0-or-later` unchanged; `GNU General Public License` and `""` give `other`;
- Bio-Oracle full run: exit 0, "catalog bio_oracle_catalog valid (24 items)", 26 JSON files written, licence link intact;
- SoilGrids subset: all 4 files identical to the `e9c5d19` baseline (keywords compared as sets).

**Not chosen:** mapping to `GPL-3.0-only` / `GPL-3.0-or-later`. The URL is the GPL v3 text, but the record doesn't say whether "or later" applies, and the converter shouldn't interpret it. If the metadata team puts an SPDX id in the GeoNetwork record, it passes through without a code change.

### 3. Reproducible keyword order ✅ `bcb864f`

**Why:** `get_keywords` deduplicated with `set()`. Python randomises string hashing, so the keyword order in `collection.json` changed on every run. Two runs of the same code never gave identical files, and outputs couldn't be compared with `diff`. Keywords were the only part of the output that changed between runs.

**Change** (`parser_interface.py`, `get_keywords`): `list(set(all_keywords))` → `list(dict.fromkeys(all_keywords))`. Duplicates are still removed by exact match. The first occurrence is kept: GeoNetwork keywords first, in the record's order, then the parser's keywords, in code order. `sorted(set(...))` was not chosen: Python sorts upper case first, and the source order would be lost.

**Result:**
- SoilGrids: `Soil, Digital soil mapping, soilgrids, aggregated, <resolution>, <variables…>`;
- Bio-Oracle: `Biogeography, Environment, Marine, Macroecology, Oceanography, <24 attribute names in EML order>`.

**Checked:**
- Bio-Oracle full run and SoilGrids subset, each run twice: byte-identical (`diff -r` empty);
- compared with the `4d136a9` output: same keyword sets with no duplicates; every other field and all item files identical (26 + 4 files, 0 differences).

### 4. `load_context()` / `DatasetContext` (C) ✅ (uncommitted)

**Why:** both `convert()` methods started with the same calls (`query_dataset`, `extract_attributes`, `get_dates`, `get_extra_fields`, plus `get_bbox` / `get_geometry` for Bio-Oracle). The date strings were converted to datetimes in two different places: SoilGrids in `create_item`, Bio-Oracle in `convert()`.

**Change:**
- `parser_interface.py`:
  - new `@dataclass(frozen=True) DatasetContext` with `dataset`, `attributes`, `start`, `end`, `date_time` (datetimes), `extra_fields`, `bbox`, `geometry` (EML bounding box);
  - new `load_context()`: queries GeoNetwork once, parses the dates once, returns the context.
- Both parsers: `convert()` starts with `ctx = self.load_context()` and reads `ctx.*`. No `fromisoformat`, `get_extractor()` or `from datetime import datetime` left in either parser.
- `bbox` / `geometry` are in the context even though SoilGrids doesn't use them: the default `locate()` of step 5 needs them.
- Unchanged: the wrapper dicts (steps 5 and 7); `build_collection(dataset, …, extra_fields)` (step 5); `get_dates` still returns strings, because `get_extents` uses them.

**Checked:**
- `diff -r` against the `bcb864f` output is empty: Bio-Oracle full run (26 files, exit 0) and SoilGrids subset (4 files, exit 0);
- no unused imports in the three files.

---

## To do

### 5. Shared `convert()` template with hooks (E) ⬜

**Why:** after step 4, the two `convert()` methods only differ in:
- which collections they build;
- which variables go into each collection;
- how an item id is made;
- where an item's bbox, geometry and assets come from.

**Change:** `ParserInterface.convert()` becomes concrete and runs:
- context;
- catalog;
- for each collection: items → `finalize_item` → `build_collection`;
- `save`.

Data classes replace the `wrapper` dicts between the steps:
```python
@dataclass
class CollectionSpec:
    collection_id: str
    keywords: list[str]
    params: dict = field(default_factory=dict)     # e.g. {"resolution": "1000"}

@dataclass
class AssetSpec:
    key: str
    href: str
    title: str
    band_name: str
    media_type: str = MediaType.GEOTIFF

@dataclass
class Footprint:
    bbox: list[float]
    geometry: dict
    assets: list[AssetSpec] = field(default_factory=list)
```
Base-class methods:
- `convert()` (concrete);
- `build_item(ctx, spec, variable)`: calls `locate()`, `create_item_id()`, `build_item_properties()` and `Utils.create_simple_item`, then adds the assets.

Hooks implemented by each parser:

| Hook | SoilGrids | Bio-Oracle |
|---|---|---|
| `collection_specs(ctx)` | one per resolution, `params={"resolution": r}` | one, `bio_oracle_collection` |
| `variables(ctx, spec)` | `VARIABLE_NAMES` | `list(ctx.attributes)` |
| `create_item_id(spec, variable)` | `{collection_id}_item_{variable}` | `variable` |
| `locate(ctx, spec, variable)` | remote GeoTIFFs → bbox/geometry + `AssetSpec` per readable file, `None` if none | base default: EML bbox/geometry, no assets |

What gets deleted:
- both `convert()` and `create_item()` methods;
- `create_collection_id(wrapper)`;
- `SoilgridsUtils.create_item_from_rasters`, which is split between `locate` and `add_data_asset` (step 6);
- the `Constants.*_key` names that only exist for the wrapper dicts.

Expected size: about 35 lines for the SoilGrids parser (now about 115), about 15 for Bio-Oracle (now about 75).

**Check:**
- `diff -r` against the step 4 output is empty for both sources;
- "no item for …" is still logged for an unknown variable.

### 6. `Utils.add_data_asset()` (F) ⬜

Done together with step 5, which needs it.

**Why:** the asset loop body in `SoilgridsUtils.create_item_from_rasters` isn't specific to SoilGrids:
- create the asset;
- `item.add_asset`;
- `eo:bands`;
- `raster:bands` with the unit.

**Change** (`misc/utils.py`):
```python
@staticmethod
def add_data_asset(item: Item, spec: AssetSpec, attribute: dict | None):
    asset = Utils.create_asset(href=spec.href, title=spec.title, media_type=spec.media_type)
    item.add_asset(spec.key, asset)
    EOExtension.ext(asset, add_if_missing=True).apply(bands=Utils.create_bands([spec.band_name]))
    if attribute and attribute.get(Constants.attribute_standard_unit_key):
        RasterExtension.ext(asset, add_if_missing=True).apply(bands=[Utils.create_raster_band(attribute)])
```
When Bio-Oracle gets assets (for example ERDDAP URLs), only its `locate()` has to return `AssetSpec`s.

**Check:** SoilGrids assets identical to the baseline (6 for `bdod`, 1 for `ocs`).

### 7. Remove the wrapper dicts, `make_id()` (D) ⏸

**Why:** the remaining `wrapper: dict` + `check_key` parameters are replaced by typed parameters; most disappear in step 5. Bio-Oracle item ids are attribute names with spaces (e.g. `Topographic slope`), which end up in directory and file names.

**Change:**
```python
@staticmethod
def make_id(*parts: str) -> str:
    """'Topographic slope' → 'topographic_slope'"""
    return "_".join(re.sub(r"[^\w\-]+", "_", p.strip()).lower() for p in parts)
```
- SoilGrids: `make_id(collection_id, "item", variable)` gives the same ids as today.
- Bio-Oracle: `make_id(variable)` **changes the published item ids**.

**Decision needed:** whether the Bio-Oracle item ids may change. Best done at the same time as the Bio-Oracle asset work.

**Check:**
- SoilGrids output unchanged;
- Bio-Oracle ids are lower case with no spaces;
- no duplicate ids.

### 8. Small clean-ups ⬜

- `stac_conversion_entry_point.py`: `add_argument('-t', ..., choices=DatasourceTypes.list())`, so argparse rejects an unknown type with a usage message (exit 2). The `else: raise Exception` branch can then be removed.
- `stac_conversion_entry_point.py`: `args = parser.parse_args()` runs at module level, so merely importing the module parses `sys.argv` (and exits 2 if `-o`/`-t` are missing). Move the parser set-up and `parse_args()` inside `if __name__ == "__main__":` (or a `main()` function) so the module can be imported, e.g. by tests.
- `soilgrids/parser.py`: remove the stale `# TODO: add geometry` (geometry is set) and the commented-out `resolutions` / `variable_names` lines. Disappears with step 5.
- `test_geonetwork.py`: add `sys.exit(1)` in the `except` block.
- Optional:
  - SoilGrids recomputes title, licence, keywords, providers and extents in `build_collection` for each resolution, and they could be computed once;
  - `extract_from_urls` sleeps 2 s after each GeoTIFF it opens, about 5 minutes per full run.

### 9. Update the documentation ⬜

After each step, update:
- `FLOWCHART_STAC_CONVERSION.md`: redraw §9–§12 after step 5. (The Bio-Oracle licence notes were already updated with step 2.)
- `REPORT_CLAUDE.md`: outdated since the first refactoring; update it or delete it.
- `REPORT_OPENCODE.md`: outdated.

---

## How each step is checked

1. **Baseline** before the change (from the previous commit):
   - SoilGrids subset: 5000 m, `bdod` + `ocs`, about 1 min instead of several;
   - Bio-Oracle: full run (seconds).
2. **Same runs after the change**, then `diff -r baseline new`: the output must be empty unless the step is meant to change the output. Since step 3 the output is byte-identical between runs.
3. **Exit codes:**
   - 0 on success;
   - 1 on an invalid catalog or unknown `-t` (2 after step 8);
   - 2 when `-t` is missing.

SoilGrids subset script (run from `openeo/` with `PYTHONPATH=.`):
```python
import sys, logging
from types import SimpleNamespace
logging.basicConfig(level=logging.WARNING)
from src.misc.soilgrids.constants import Constants as C
C.RESOLUTIONS = ["5000"]; C.VARIABLE_NAMES = ["bdod", "ocs"]
from src.misc.soilgrids.parser import Parser
Parser(arguments=SimpleNamespace(type="soilgrids", output_path=sys.argv[1])).run()
```
```bash
PY=/home/bmd/miniforge3/envs/openeo_api/bin/python
PYTHONPATH=. $PY run_subset.py /path/to/out_sg
$PY -m src.stac_conversion_entry_point -t bio_oracle -o /path/to/out_bio; echo "exit=$?"
```
