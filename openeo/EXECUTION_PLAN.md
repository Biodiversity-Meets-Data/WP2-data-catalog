# Execution plan: STAC conversion refactoring

Tracks the refactoring of `src/` (`parser_interface.py`, `misc/soilgrids/parser.py`, `misc/bio_oracle/parser.py`).
The goal is to move everything the two parsers have in common into `ParserInterface`, so that each parser only describes its datasource.

Status legend: ✅ done · ⬜ to do · ⏸ waiting on a decision

Last updated: 2026-12-15, after commit `f7635e8` ("ai refactoring, add custom exceptions/errors") and the uncommitted step 11.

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
| 4 | `load_context()` / `DatasetContext` (C) | ✅ | `9d57cfc` |
| 5 | Shared `convert()` with hooks (E) | ✅ | `3f95090` |
| 6 | `Utils.add_data_asset()` (F) | ✅ | `3f95090` |
| 7 | Normalised item ids, `make_id()` (D) | ✅ | `0780ef0` |
| 8 | Small clean-ups | ✅ | `6f35366` |
| 9 | Update the documentation | ✅ | `9da3513` |
| 10 | Specific exceptions | ✅ | `f7635e8` |
| 11 | Item title and description from the EML attribute | ✅ | uncommitted |

All steps done. Further work: see "Follow-ups (outside this plan)".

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

### 4. `load_context()` / `DatasetContext` (C) ✅ `9d57cfc`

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

### 5. Shared `convert()` with hooks (E) ✅ `3f95090`

**Why:** after step 4, the two `convert()` methods only differed in:
- which collections they build;
- which variables go into each collection;
- how an item id is made;
- where an item's bbox, geometry and assets come from.

**Change:**
- `parser_interface.py`:
  - frozen dataclasses `CollectionSpec(collection_id, keywords, params)`, `AssetSpec(key, href, title, band_name, media_type=GeoTIFF)` and `Footprint(bbox, geometry, assets)`; they replace the `wrapper` dicts;
  - concrete `convert()`: `load_context` → `create_catalog` → for each `CollectionSpec`: for each variable `build_item` (None → warning "no item for …") → `finalize_item` → `build_collection` → `save`;
  - `build_item(ctx, spec, variable)`: `locate()` → `create_item_id()` → `build_item_properties()` → `Utils.create_simple_item` → `Utils.add_data_asset` for each `AssetSpec`;
  - hooks: abstract `collection_specs(ctx)`, `variables(ctx, spec)`, `create_item_id(spec, variable)`; `locate(ctx, spec, variable)` with a default that returns the EML bbox/geometry and no assets.
- `soilgrids/parser.py` (116 → 56 lines): class attributes + the 3 required hooks + `locate()` (remote GeoTIFFs → `Footprint` with one `AssetSpec` per readable file, `None` if none).
- `bio_oracle/parser.py` (66 → 25 lines): class attributes + the 3 required hooks; uses the default `locate()`.

**Deleted:**
- both parsers' `convert()`, `create_item(wrapper)`, `create_collection_id(wrapper)`;
- the stale `# TODO: add geometry` and commented-out lines (were in step 8);
- `SoilgridsUtils.create_item_from_rasters` and its imports (`EOExtension`, `RasterExtension`, `GlobalUtils`);
- 8 constants used only by the wrapper dicts: `variable_name_key`, `item_id_key`, `entries_key`, `attributes_key`, `properties_key`, `collection_id_key`, `items_key`, `bbox_key`.

**Checked:**
- `diff -r` against the `9d57cfc` output is empty: Bio-Oracle full run (26 files, exit 0), SoilGrids subset (4 files, exit 0; `bdod` 6 assets, `ocs` 1);
- SoilGrids subset with `["ocs", "doesnotexist"]`: logs "no item for doesnotexist", catalog valid with 1 item, exit 0;
- a parser missing hooks fails with `TypeError: Can't instantiate abstract class … create_item_id, variables`;
- no leftover references to the deleted names; no unused imports.

### 6. `Utils.add_data_asset()` (F) ✅ `3f95090`

**Change** (`misc/utils.py`): `add_data_asset(item, key, href, title, media_type, band_name, attribute)`. It creates the asset, adds it to the item, sets `eo:bands`, and sets `raster:bands` (unit) when the variable has an EML attribute. This was the loop body of `create_item_from_rasters`.
- It takes plain arguments, not an `AssetSpec`: `misc/utils.py` can't import from `parser_interface.py`, which imports it.
- The condition is `attribute is not None`, the same as the former `if variable_name in attributes`.
- `create_asset_from(entry)` and the unused `MediaType` import were deleted.

**Checked:** with step 5 (SoilGrids assets byte-identical).

### 7. Normalised item ids: `make_id()` (D) ✅ `0780ef0`

**Decision (2026-12-15):** the Bio-Oracle item ids may change; lower case.

**Change:**
- `parser_interface.py`:
  - `ID_INVALID_CHARS` pattern;
  - static `make_id(*parts)`: parts joined with `_`, lower case, runs of other characters than letters, digits, `_`, `-` replaced by `_`, leading/trailing `_` removed;
  - `convert()` raises `ValueError("duplicate item id …")` when two variables of a collection give the same id. Before, the second item silently overwrote the first one's file.
- SoilGrids `create_item_id`: `make_id(spec.collection_id, "item", variable)`, same ids as before. `SoilgridsUtils.create_item_id` deleted.
- Bio-Oracle `create_item_id`: `make_id(variable)`.

**Result:** 5 of the 24 Bio-Oracle item ids change; the original name stays in `bio_oracle:variable`.

| Old id | New id |
|---|---|
| `Bathymetry` | `bathymetry` |
| `Topographic slope` | `topographic_slope` |
| `Topographic aspect` | `topographic_aspect` |
| `Topographic position index` | `topographic_position_index` |
| `Terrain ruggedness index` | `terrain_ruggedness_index` |

**Checked:**
- SoilGrids subset: `diff -r` against the `3f95090` output is empty;
- Bio-Oracle full run: exit 0, valid (24 items); 19 items byte-identical; the 5 renamed items differ only in `id`; `collection.json` differs only in the 5 item links; `catalog.json` identical;
- `make_id`: the 5 names above, `tas` unchanged, `pH (total)` → `ph_total`, SoilGrids parts unchanged;
- duplicate check: `['Topographic slope', 'topographic_slope']` → `ValueError: duplicate item id 'topographic_slope' in collection bio_oracle_collection`;
- no leftover references, no unused imports.

**To do outside the code:**
- `catalog.save()` doesn't delete files: delete `data/output/bio_oracle/` before the next real run, or the 5 old item folders stay next to the new ones;
- update anything that refers to the 5 old ids (openEO `load_stac` calls, STAC API ingestion).

### 8. Small clean-ups ✅ `6f35366`

**8a. `stac_conversion_entry_point.py`:**
- `build_argument_parser()` + `main(argv=None) -> int`, `if __name__ == "__main__": sys.exit(main())`; `logging.basicConfig` and `parse_args()` are in `main()`, so importing the module does nothing;
- `-t` has `choices=DatasourceTypes.list()`: an unknown type gives the argparse usage message and exit 2 (before: exit 1);
- `PARSERS` dict instead of `if/elif/else`.

**8b. `test_geonetwork.py`:** same `main()` pattern; exit 1 when the query fails (before: exit 0).

**8c. Deleted (no caller anywhere in the repository):**
- `misc/utils.py`: `create_providers`, `parse_bands`, `infer_extents_from` (referenced the nonexistent `item.geometry_key`), `get_bbox_and_footprint`, the static `manage_arguments`; imports `os`, `json`, `pystac`, `shapely`, `Polygon`, `mapping`, `shape`, `rasterio`;
- `soilgrids/utils.py`: `generate_file_names`, `generate_file_names_for`, `extract_meta_data_from_raster`; import `Polygon`;
- `bio_oracle/utils.py` (empty `class Utils: pass`).

**8d. Not done (decided):** caching `build_collection` values across SoilGrids resolutions (negligible cost); removing the 2 s sleep in `extract_from_urls` (files.isric.org rate limit).

**Checked:**
- `diff -r` against the `0780ef0` output is empty: Bio-Oracle full run (26 files), SoilGrids subset run through `main([...])` (4 files);
- exit codes: success 0; no arguments 2; `-t foo` 2 (`invalid choice: 'foo' (choose from soilgrids, bio_oracle)`); output path under a file 1;
- `-h` shows `-t {soilgrids,bio_oracle}`;
- `python -c "import src.stac_conversion_entry_point, src.test_geonetwork"`: exit 0, no output;
- `test_geonetwork`: SoilGrids uuid → valid JSON, exit 0; unknown uuid → exit 1;
- no leftover references; no unused imports in any file under `src/`.

---

### 9. Update the documentation ✅ `9da3513`

- `REPORT_OPENCODE.md` deleted: it described files that no longer exist. Its findings that still apply are listed under "Follow-ups" below. (`REPORT_CLAUDE.md` had already been removed.)
- `TODO.md`: done items struck through (providers, licence link, GeoNetwork link), broken `~~add units~` fixed; open items kept.
- `README.md`:
  - new "Conversion code" section (command, exit codes, shared `convert()`, class attributes and hooks, how to add a datasource, stale output warning);
  - "Geonetwork": the Elasticsearch payload notes and "requires code refactoring" replaced by the formatter endpoint the code uses, both uuids, and the values taken from the record;
  - "Bio-oracle": empty heading named "Conversion", note on item ids;
  - STAC API `curl` examples unchanged (hand-written requests for the STAC server, not converter output).
- `FLOWCHART_STAC_CONVERSION.md`: header points to `6f35366`.

### 10. Specific exceptions ✅ `f7635e8`

Added after the plan, from the Follow-ups. No STAC output change; exit codes unchanged (1 on failure).

| Where | Before | After |
|---|---|---|
| `misc/utils.py` `check_key` | `Exception("missing key …")` | `MetadataError("missing key 'x' in GeoNetwork record (found: <keys>)")` |
| `geonetwork/extraction.py` `parse_attributes` | `Exception("attribute … already exists")` | `MetadataError("attribute '…' appears more than once in the GeoNetwork record")` |
| `geonetwork/extraction.py` `check_http_response` | `if status_code != 200: raise Exception(...)` | `response.raise_for_status()` → `requests.HTTPError` (status, reason, url) |
| `soilgrids/utils.py` `extract_band_from_name` (×2) | `Exception(...)` | `ValueError` naming the file, the expected parts / known bands |

- New `src/misc/errors.py`: `MetadataError(ValueError)`, for a GeoNetwork record that lacks a required value or is inconsistent. All 43 `check_key` calls read the record.
- `main()` and `test_geonetwork` keep a single `except Exception` with the traceback.

**Checked:**
- no `raise Exception` left in `src/`; no unused imports;
- `diff -r` against the `9da3513` output is empty (Bio-Oracle full run, SoilGrids subset via `main()`);
- `check_key("x", {"b": 1, "a": 2})` → `MetadataError: … (found: a, b)`; `{}` → `found: none`; `[1]` → `found: list`;
- duplicate attribute → `MetadataError`; `bdod_0-5cm_mean` and `bdod_0-7cm_mean_1000` → `ValueError` with the file name; a valid name still returns `0-5cm`;
- `test_geonetwork -d 00000000-…` → exit 1, `requests.exceptions.HTTPError: 404 Client Error: Not Found for url: …/formatters/json`.

### 11. Item title and description from the EML attribute ✅ (uncommitted)

**Why:** every GeoNetwork attribute has a label and a definition (e.g. `bdod`: "Bulk density", "Bulk density of the fine earth fraction"), but only the unit was used. The record is the source; the code does not hard-code definitions.

**Change:**
- `misc/constants.py`: `attribute_label_key = "attributeLabel"`, `attribute_definition_key = "attributeDefinition"`; STAC item fields `stac_title_key = "title"`, `stac_description_key = "description"` (separate from the existing `title_key`, which names the record's project title and the SoilGrids file entries).
- `parser_interface.py` `build_item_properties`: one loop copies unit → `unit`, label → `title`, definition → `description`; values that are missing, `None`, `""` or `[]` (the EML empty value) are left out. Unit behaviour unchanged.

**Result:**

| | Items | `title` | `description` |
|---|---|---|---|
| SoilGrids (per resolution) | 14 | 13 (not `wv0033`) | 10 (not `ocd`, `ocs`, `phh2o`, `wv0033`) |
| Bio-Oracle | 24 | 24 | 16 |

**Checked:**
- against fresh `f7635e8` outputs: the only differences are the added `title` / `description` strings (Bio-Oracle 26 files, SoilGrids subset 4 files); all items valid; no `[]` written;
- `bdod`: title "Bulk density", description "Bulk density of the fine earth fraction"; `ocs`: title only; Bio-Oracle `topographic_slope`: title only;
- all 14 SoilGrids variables via `build_item_properties` with the real record: 13 titles, 10 descriptions.

---

## Follow-ups (outside this plan)

| Item | Where | Origin |
|---|---|---|
| Unit tests (pytest): `make_id`, `to_stac_license`, `get_keywords`, `extract_band_from_name`, `generate_url`; CLI tests through `main([...])` | new `tests/` | old OpenCode report |
| ~~`variables_name` → `variable_name`~~ (done, uncommitted, by hand) | `soilgrids/utils.py` (`generate_urls`) | old OpenCode report |
| Lint/format config (`pyproject.toml` with ruff) | `openeo/` | old OpenCode report |
| Bio-Oracle assets: its own `locate()` returning `AssetSpec`s (e.g. ERDDAP URLs) | `bio_oracle/parser.py` | steps 5 and 7 |
| GeoNetwork record fixes, for the metadata team: SoilGrids attribute `wv003` should be `wv0033` (so the `wv0033` items get no unit, `raster:bands` unit, title or description); Bio-Oracle label "Topographic slode" → "Topographic slope"; empty definitions for `ocd`, `ocs`, `phh2o` and 8 Bio-Oracle attributes | GeoNetwork records | step 11 |
| Check the SoilGrids units: the record gives conventional units (e.g. `bdod` kg/dm³), the GeoTIFFs may store mapped units (cg/cm³, factor 100); if so, add `raster:bands[].scale` | `misc/utils.py` (`add_data_asset`) | step 11 |
| Item-level licence; CRS read from the GeoTIFF instead of the hard-coded `PROJ_CODE`; record missing GeoTIFFs in the STAC output, not only in the log; BMD link | | `TODO.md` |

## How each step is checked

1. **Baseline** before the change (from the previous commit):
   - SoilGrids subset: 5000 m, `bdod` + `ocs`, about 1 min instead of several;
   - Bio-Oracle: full run (seconds).
2. **Same runs after the change**, then `diff -r baseline new`: the output must be empty unless the step is meant to change the output. Since step 3 the output is byte-identical between runs.
3. **Exit codes:**
   - 0 on success;
   - 1 on a failed conversion (e.g. invalid catalog);
   - 2 on an unknown `-t`;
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
