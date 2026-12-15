# STAC conversion flow: `-t soilgrids` and `-t bio_oracle`

> These flowcharts describe the code as of commit `f7635e8` ("ai refactoring, add custom exceptions/errors") plus the uncommitted step 11 (item title and description from the EML attribute), 2026-12-15.

```bash
python -m src.stac_conversion_entry_point -t soilgrids  -o data/output/soilgrids/
python -m src.stac_conversion_entry_point -t bio_oracle -o data/output/bio_oracle/
```

Contents:

1. [Overview: both datasources](#1-overview-both-datasources)
2. Shared steps:
   - [parser construction](#2-parser-construction-shared)
   - [GeoNetwork query](#3-querying-the-geonetwork-dataset-shared)
   - [dataset-level extraction, `load_context`](#4-dataset-level-extraction-shared)
   - [building one item: `build_item`, `finalize_item`](#5-building-one-item-shared)
   - [`build_collection`](#6-build_collection-shared)
   - [providers](#7-providers-extracted-from-the-eml-shared)
   - [`save`](#8-save-validate-then-write-shared)
3. SoilGrids: [hooks](#9-soilgrids-hooks), [`locate()`: remote GeoTIFFs](#10-soilgrids-locate-remote-geotiffs)
4. Bio-Oracle: [hooks](#11-bio-oracle-hooks), [`locate()`: base default](#12-bio-oracle-locate-base-default)
5. [Side-by-side comparison and output](#13-side-by-side-comparison)

Legend: boxes marked **(base)** are methods of `ParserInterface` (`src/parser_interface.py`), used by both parsers. Boxes marked **(hook)** are methods each parser defines; the base class calls them.

## 1. Overview: both datasources

Both datasources follow the same code path: `ParserInterface.convert()`. The parsers only define the hooks listed below the chart.

```mermaid
flowchart TD
  A["python -m src.stac_conversion_entry_point<br/>sys.exit(main())<br/>(importing the module does nothing)"] --> A1["main(): logging.basicConfig<br/>build_argument_parser().parse_args()<br/>-o output_path, -t type (choices: soilgrids, bio_oracle)"]
  A1 --> A0{"-o given and<br/>-t one of the choices ?"}
  A0 -- "no" --> AX["argparse usage error<br/>exit code 2"]
  A0 -- "yes" --> B["PARSERS[args.type](arguments=args)<br/>soilgrids → SoilgridsParser · bio_oracle → BioOracleParser<br/><i>see §2</i>"]
  B --> D["converter.run() (base)<br/>log 'start', record start time"]
  D --> CV["convert() (base)"]
  CV --> C1["ctx = load_context() (base)<br/>GeoNetwork query, attributes, dates,<br/>extra_fields, EML bbox/geometry<br/><i>see §3, §4</i>"]
  C1 --> C2["catalog = create_catalog() (base)<br/>id = CATALOG_ID"]
  C2 --> L1{{"for spec in collection_specs(ctx) (hook)<br/>soilgrids: 2 (one per resolution) · bio_oracle: 1"}}
  L1 --> L2{{"for variable in variables(ctx, spec) (hook)<br/>soilgrids: 14 · bio_oracle: 24"}}
  L2 --> BI["item = build_item(ctx, spec, variable) (base)<br/>calls locate (hook) and create_item_id (hook)<br/><i>see §5</i>"]
  BI --> N{"item is None ?"}
  N -- "yes" --> W["log warning 'no item for {variable}'"]
  N -- "no" --> DUP{"item.id already used<br/>in this collection ?"}
  DUP -- "yes" --> DX["raise ValueError<br/>duplicate item id"]
  DUP -- "no" --> FI["items.append(finalize_item(item)) (base)<br/>via links + item.validate()"]
  W --> L2
  FI --> L2
  L2 -- "done" --> BC["build_collection(ctx.dataset, spec.collection_id, items,<br/>spec.keywords, ctx.extra_fields) (base)<br/>catalog.add_child(collection)<br/><i>see §6</i>"]
  BC --> L1
  L1 -- "done" --> SAVE["save(catalog) (base)<br/>normalize_hrefs → validate_all → save<br/><i>see §8</i>"]
  SAVE --> H["run(): log 'end in elapsed'<br/>main() returns 0 → exit code 0"]

  X["main(): except Exception:<br/>logger.exception('global exception ...')<br/>returns 1 → exit code 1"]
  B -. "any exception" .-> X
  C1 -. "any exception" .-> X
  BI -. "any exception<br/>(e.g. unknown band name)" .-> X
  FI -. "invalid item" .-> X
  DX -.-> X
  SAVE -. "invalid catalog / collection / item<br/>(nothing written)" .-> X
```

| Hook | Required | SoilGrids (§9, §10) | Bio-Oracle (§11, §12) |
|---|---|---|---|
| `collection_specs(ctx)` | yes | one `CollectionSpec` per resolution, `params = {resolution}` | one `CollectionSpec`, keywords = attribute names |
| `variables(ctx, spec)` | yes | the 14 `VARIABLE_NAMES` | the EML attribute names |
| `create_item_id(spec, variable)` | yes | `make_id(collection_id, 'item', variable)` | `make_id(variable)` |
| `locate(ctx, spec, variable)` | no | remote GeoTIFFs → bbox, geometry, one `AssetSpec` per readable file; `None` if none | base default: EML bbox/geometry, no assets |

## 2. Parser construction (shared)

Neither parser has its own `__init__`: each one declares its identity as class attributes, and `ParserInterface.__init__(arguments)` reads them.

| Class attribute | Base default | SoilGrids | Bio-Oracle |
|---|---|---|---|
| `DATASET_UUID` (required) | none | `8315df49-…` | `751bbbe1-…` |
| `CATALOG_ID` (required) | none | `soilgrids_catalog` | `bio_oracle_catalog` |
| `PROJ_CODE` | `None` (no `proj:code`) | `ESRI:54052` (Homolosine) | `EPSG:4326` |
| `SOURCE_URLS` | `()` | `(isric.org, files.isric.org/…/data_aggregated)` | `()` (inherited) |
| `BBOX_CRS` (SoilGrids only) | none | `EPSG:4326`: CRS the raster bounds are reprojected to | none |

```mermaid
flowchart TD
  A["SoilgridsParser(arguments=args)<br/>or BioOracleParser(arguments=args)"] --> B["ParserInterface.__init__(arguments) (base)"]
  B --> B0{"DATASET_UUID and CATALOG_ID<br/>set on the class ?"}
  B0 -- "no" --> BX["raise TypeError<br/>'… must define the class attribute …'<br/>→ sys.exit(1)"]
  B0 -- "yes" --> B2["self.VARIABLE_KEY = arguments.type + ':variable'<br/>→ 'soilgrids:variable' / 'bio_oracle:variable'"]
  B2 --> B3["self.manage_arguments(arguments)<br/>(default: no-op, not overridden)"]
  B3 --> B4["self.output_path = arguments.output_path<br/>self.type = arguments.type"]
```

## 3. Querying the GeoNetwork dataset (shared)

| Datasource | `DATASET_UUID` |
|---|---|
| soilgrids | `8315df49-bde3-4138-8f71-9b722f3afd06` |
| bio_oracle | `751bbbe1-0e57-4981-87b0-e2e0e8dfd00e` |

```mermaid
flowchart TD
  A["self.query_dataset() (base)<br/>uuid = self.DATASET_UUID"] --> A1["get_extractor()<br/>GeonetworkUtils.get_extraction_instance()<br/>lazy import → ExtractionEML()"]
  A1 --> C["Extraction.query_dataset(uuid)<br/>geonetwork/extraction.py"]
  C --> D["GeonetworkUtils.build_catalog_url(uuid)<br/>https://metadatacatalogue.lifewatch.eu<br/>/srv/api/records/{uuid}/formatters/json"]
  D --> E["requests.get(url, Accept: application/json,<br/>timeout = 30 s)"]
  E --> F["ExtractionEML.check_response"]
  F --> G{"check_http_response:<br/>response.raise_for_status()<br/>4xx / 5xx ?"}
  G -- "yes" --> HX["requests.HTTPError<br/>e.g. '404 Client Error: Not Found for url: …'"]
  G -- "no" --> H["response.json()"]
  H --> I["Utils.check_key('dataset', json)"]
  I --> J["check_dataset: keys must exist<br/>project, creator, contact, metadataProvider,<br/>methods, keywordSet, licensed"]
  J --> K["return dataset (EML dict)"]
  I -. "missing key" .-> GX["MetadataError (ValueError)<br/>missing key 'x' in GeoNetwork record<br/>(found: …)"]
  J -. "missing key" .-> GX
```

## 4. Dataset-level extraction (shared)

`load_context()` (base) is the first call of both `convert()` methods. It queries GeoNetwork once and returns a frozen `DatasetContext`, which is used by every collection and item.

```mermaid
flowchart TD
  L["ctx = self.load_context() (base)"] --> Q["dataset = self.query_dataset()<br/><i>see §3</i>"]
  Q --> C["self.get_dates(dataset) (base)"]
  C --> C1["coverage.temporalCoverage[0]<br/>beginDate[0], endDate[0]"]
  C1 --> C2{"'datetime' in temporal ?"}
  C2 -- "yes" --> C3["date_time = datetime[0]"]
  C2 -- "no" --> C4["date_time = end_date"]
  C3 --> B
  C4 --> B
  B["extractor.extract_attributes(dataset)"] --> B1["dataset.dataTable.attributeList"]
  B1 --> B2["parse_attributes → dict keyed by attributeName<br/>(duplicate name → MetadataError)"]
  B2 --> D["datetime.fromisoformat on start, end, date_time<br/>(the only place dates are parsed)"]
  D --> E["get_extra_fields(dataset) (base)"]
  E --> E1["methods[0].citation[0] → sci:citation"]
  E1 --> E2["regex 10.\\d{4,9}/\\S+ → sci:doi"]
  E2 --> E3{"self.PROJ_CODE is not None ?"}
  E3 -- "yes" --> E4["proj:code = PROJ_CODE<br/>soilgrids: ESRI:54052 · bio_oracle: EPSG:4326"]
  E3 -- "no" --> E5["no proj:code"]
  E4 --> G
  E5 --> G
  G["get_bbox(dataset) → [W, S, E, N]<br/>get_geometry(dataset) → GeoJSON box<br/>(EML boundingCoordinates)"] --> R["return DatasetContext"]
```

| `DatasetContext` field | Content | Used by |
|---|---|---|
| `dataset` | EML `dataset` dict | `build_collection` (title, licence, keywords, providers, extent) |
| `attributes` | EML attributes keyed by `attributeName` | item properties (unit); SoilGrids `raster:bands`; Bio-Oracle item list |
| `start`, `end`, `date_time` | `datetime` objects | every item |
| `extra_fields` | `sci:citation`, `sci:doi`, `proj:code` | items and collections |
| `bbox`, `geometry` | EML bounding box | Bio-Oracle items (SoilGrids reads them from the rasters) |

## 5. Building one item (shared)

```mermaid
flowchart TD
  A["build_item(ctx, spec, variable) (base)"] --> L["footprint = locate(ctx, spec, variable) (hook)<br/>Footprint(bbox, geometry, assets: list[AssetSpec])"]
  L --> N{"footprint is None ?"}
  N -- "yes" --> R0["return None<br/>(convert() logs 'no item for {variable}')"]
  N -- "no" --> ID["item_id = create_item_id(spec, variable) (hook)"]
  ID --> P["properties = build_item_properties(<br/>ctx.extra_fields, variable, ctx.attributes) (base)"]
  P --> I["Utils.create_simple_item<br/>id, footprint.bbox, footprint.geometry,<br/>ctx.date_time, ctx.start, ctx.end, properties<br/>extensions eo, proj, raster, sci"]
  I --> AS{{"for asset in footprint.assets"}}
  AS --> AD["Utils.add_data_asset(item, key, href, title,<br/>media_type, band_name, ctx.attributes.get(variable))"]
  AD --> AD1["create_asset (roles=['data'])<br/>item.add_asset(key, asset)"]
  AD1 --> AD2["EOExtension: eo:bands = [band_name]"]
  AD2 --> AD3{"EML attribute for the variable ?"}
  AD3 -- "yes" --> AD4["RasterExtension: raster:bands = [unit]"]
  AD3 -- "no" --> AS
  AD4 --> AS
  AS -- "done" --> R["return item<br/>→ finalize_item in convert()"]
```

```mermaid
flowchart LR
  subgraph P["build_item_properties(extra_fields, variable, attributes) (base)"]
    direction TB
    P1["properties = extra_fields.copy()<br/>(sci:citation, sci:doi, proj:code)"] --> P2["properties[VARIABLE_KEY] = variable"]
    P2 --> P3{{"for each EML field → STAC property<br/>attributeStandardUnit → unit<br/>attributeLabel → title<br/>attributeDefinition → description"}}
    P3 --> P4{"attributes[variable].field<br/>non-empty ?"}
    P4 -- "yes" --> P5["properties[property] = value"]
    P4 -- "no (missing, None, '' or [])" --> P6["property left out"]
  end
  subgraph F["finalize_item(item) (base)"]
    direction TB
    F1["item.add_links(create_links())"] --> F2["item.validate()<br/>core + declared extensions<br/>raises STACValidationError"]
  end
  subgraph L["create_links() (base)"]
    direction TB
    L1["[*SOURCE_URLS, GeoNetwork record url<br/>build_catalog_url(DATASET_UUID)]"] --> L2["new Link(rel=via, text/html)<br/>per url, per call"]
  end
  F1 -.-> L
```

## 6. `build_collection` (shared)

This runs once per collection: twice for SoilGrids (one per resolution), once for Bio-Oracle.

```mermaid
flowchart TD
  A["build_collection(dataset, collection_id, items,<br/>extra_keywords, extra_fields) (base)"] --> T
  T["get_collection_title:<br/>project.title, project.abstract[0]"] --> LIC
  LIC["get_collection_license:<br/>licensed.licenseName, licensed.url<br/>(GeoNetwork values, not modified)"] --> SL
  SL{"to_stac_license(name)<br/>matches ^[\w\-.+]+$ ?"}
  SL -- "yes (e.g. CC-BY-4.0)" --> CC
  SL -- "no (e.g. 'GNU General Public License')<br/>log info" --> OT["license = 'other'"]
  OT --> CC
  CC["create_collection → Utils.create_collection<br/>license = STAC value<br/>extent = get_extents (EML dates + EML bbox)<br/>keywords = get_keywords (EML keywords + extra,<br/>duplicates removed, order kept)<br/>providers = get_providers (§7)<br/>extensions: scientific, projection<br/>extra_fields: sci:citation, sci:doi, proj:code"] --> LL
  LL["add_link(rel=license, text/html,<br/>href = licensed.url, title = original licence name)"] --> LV
  LV["add_links(create_links())<br/>rel=via links (§5)"] --> AI
  AI["add_items(items)"] --> R["return collection"]
```

| Licence | GeoNetwork `licenseName` | STAC `license` | `rel=license` link title |
|---|---|---|---|
| soilgrids | `CC-BY-4.0` | `CC-BY-4.0` | `CC-BY-4.0` |
| bio_oracle | `GNU General Public License` | `other` | `GNU General Public License` → gpl-3.0.en.html |

| Extra keywords | Value |
|---|---|
| soilgrids | `['soilgrids', 'aggregated', resolution] + 14 variable names` |
| bio_oracle | the EML attribute names (`list(attributes.keys())`) |

## 7. Providers extracted from the EML (shared)

```mermaid
flowchart LR
  A["ExtractionEML.extract_providers(dataset)"] --> B["creator[] → extract_person<br/>individualName (surName givenName)<br/>email, userId as url<br/>(empty → None, field omitted)<br/>roles: PRODUCER"]
  A --> C["contact → organizationName, email<br/>roles: PRODUCER, LICENSOR, HOST"]
  A --> D["BMD project (hard-coded)<br/>url: BMD DOI<br/>roles: PROCESSOR, HOST"]
  A --> E["LifeWatch ERIC Metadata Catalogue<br/>(hard-coded)<br/>roles: PROCESSOR, HOST"]
  A --> F["metadataProvider → extract_person<br/>roles: PROCESSOR"]
  A --> G["Swiss Institute of Bioinformatics<br/>(hard-coded)<br/>roles: PROCESSOR"]
```

## 8. `save`: validate, then write (shared)

```mermaid
flowchart TD
  A["save(catalog) (base)"] --> B["catalog.normalize_hrefs(output_path)<br/>sets self/parent/root/child/item hrefs"]
  B --> C["catalog.validate_all()<br/>catalog → each collection → each item<br/>stops at the first invalid object"]
  C -- "valid" --> D["log 'catalog {id} valid ({n} items)'"]
  D --> E["catalog.save(SELF_CONTAINED)<br/>writes catalog.json, collection.json, item JSONs"]
  C -- "STACValidationError" --> X["propagates to entry point<br/>→ logged, sys.exit(1)<br/><b>nothing written</b>; previous output left as is"]
```

## 9. SoilGrids: hooks

```mermaid
flowchart TD
  CS["collection_specs(ctx) (hook)"] --> CS1{{"for resolution in RESOLUTIONS ['1000', '5000']"}}
  CS1 --> CS2["CollectionSpec(<br/>collection_id = 'soilgrids_collection_{resolution}m',<br/>keywords = ['soilgrids', 'aggregated', resolution] + 14 variables,<br/>params = {resolution})"]
  V["variables(ctx, spec) (hook)"] --> V1["VARIABLE_NAMES: bdod, cec, cfvo, clay, nitrogen, ocd, ocs,<br/>phh2o, sand, silt, soc, wv0010, wv0033, wv1500"]
  ID["create_item_id(spec, variable) (hook)"] --> ID1["make_id(spec.collection_id, 'item', variable) (base)<br/>'{collection_id}_item_{variable}'<br/>(already lower case, no special characters)"]
```

## 10. SoilGrids: `locate()`: remote GeoTIFFs

```mermaid
flowchart TD
  A["locate(ctx, spec, variable) (hook)"] --> B["SoilgridsUtils.generate_entries(spec.params.resolution, [variable])"]
  B --> B1["generate_urls × 7 band names<br/>0-5, 5-15, 15-30, 30-60, 60-100, 100-200, 0-30 cm"]
  B1 --> B2["url = files.isric.org/soilgrids/latest/data_aggregated/<br/>{res}m/{var}/{var}_{band}_mean_{res}.tif"]
  B2 --> B3["entries: {href, title = file stem, resolution}"]
  B3 --> G["extract_from_urls(hrefs, self.BBOX_CRS = 'EPSG:4326')"]
  G --> G1{{"for each url"}}
  G1 --> G2["rasterio.open(url) (remote GeoTIFF)"]
  G2 -- "ok" --> G3["transform_bounds(src.crs → EPSG:4326)<br/>→ shapely box, append<br/>time.sleep(2)"]
  G2 -- "RasterioIOError" --> G4["log 'CANNOT OPEN url'<br/>append to missing"]
  G3 --> G1
  G4 --> G1
  G1 -- "done" --> G5["unary_union(boxes) → geometry, bbox"]
  G5 --> H{"all urls missing ?"}
  H -- "yes" --> H1["return None<br/>(no item)"]
  H -- "no" --> J{{"for each entry"}}
  J --> J0{"href in missing ?"}
  J0 -- "yes" --> JS["log warning 'skipping {href}'"]
  JS --> J
  J0 -- "no" --> J1["extract_band_from_name(title)<br/>split '_' → must be 4 tokens, band known<br/>(else ValueError, with the file name)"]
  J1 --> J2["AssetSpec(key = title, href, title,<br/>band_name, media_type = GeoTIFF)"]
  J2 --> J
  J -- "done" --> R["return Footprint(bbox, geometry, assets)<br/>6 assets per variable, 1 for ocs"]
```

The base class then builds the item and adds the assets (§5), with `eo:bands` and `raster:bands` (unit).

## 11. Bio-Oracle: hooks

```mermaid
flowchart TD
  CS["collection_specs(ctx) (hook)"] --> CS1["[CollectionSpec(<br/>collection_id = 'bio_oracle_collection',<br/>keywords = list(ctx.attributes))]<br/>a single collection"]
  V["variables(ctx, spec) (hook)"] --> V1["list(ctx.attributes)<br/>24 EML attribute names, in EML order"]
  ID["create_item_id(spec, variable) (hook)"] --> ID1["make_id(variable) (base)<br/>lower case, other characters than letters,<br/>digits, '_', '-' → '_'<br/>e.g. 'tas' → 'tas', 'Topographic slope' → 'topographic_slope'<br/>(original name kept in bio_oracle:variable)"]
```

## 12. Bio-Oracle: `locate()`: base default

Bio-Oracle doesn't override `locate()`. The base default returns the GeoNetwork bounding box with no assets.

```mermaid
flowchart TD
  A["locate(ctx, spec, variable) (base default)"] --> F["return Footprint(bbox = ctx.bbox, geometry = ctx.geometry)<br/>assets = []"]
  F --> I["build_item (§5): same bbox + geometry for every item,<br/>no assets; properties: bio_oracle:variable,<br/>unit only if non-empty (6 attributes have none)"]
  I --> FI["finalize_item: 1 via link (GeoNetwork record)<br/>+ item.validate()"]
```

When Bio-Oracle gets data files (e.g. ERDDAP URLs), only `locate()` has to be written: it returns a `Footprint` with `AssetSpec`s, and the base class adds the assets.

## 13. Side-by-side comparison

| Step | `-t soilgrids` | `-t bio_oracle` |
|---|---|---|
| Parser definition | class attributes `DATASET_UUID`, `CATALOG_ID`, `PROJ_CODE`, `SOURCE_URLS`, `BBOX_CRS`; hooks `collection_specs`, `variables`, `create_item_id`, `locate` | class attributes `DATASET_UUID`, `CATALOG_ID`, `PROJ_CODE`; hooks `collection_specs`, `variables`, `create_item_id` |
| GeoNetwork uuid | `8315df49-…` | `751bbbe1-…` |
| Catalog id | `soilgrids_catalog` | `bio_oracle_catalog` |
| Collections | 2: `soilgrids_collection_1000m` and `_5000m` | 1: `bio_oracle_collection` |
| Items | 14 per collection (hard-coded variable list) | 1 per EML attribute (24) |
| Item id | `make_id(collection_id, 'item', variable)` = `{collection_id}_item_{variable}` | `make_id(attribute)`: 19 unchanged, 5 normalised (`Bathymetry` → `bathymetry`, `Topographic slope` → `topographic_slope`, …) |
| Item geometry/bbox (`locate`) | from remote raster bounds, reprojected to EPSG:4326 | base default: EML bounding box, the same for all items |
| Assets | 1 per readable GeoTIFF depth (6, or 1 for `ocs`) | **none** |
| Remote data access | 196 `rasterio.open` calls + 2 s sleep per success | none |
| `proj:code` | `ESRI:54052` (Homolosine) | `EPSG:4326` |
| Variable property | `soilgrids:variable` | `bio_oracle:variable` |
| Unit | `properties.unit` (if non-empty) + `raster:bands[].unit` | `properties.unit` only (if non-empty) |
| `via` links (collection and items) | 3: isric.org, files.isric.org, GeoNetwork record | 1: GeoNetwork record (`SOURCE_URLS = ()`, inherited) |
| Item validation | `finalize_item`, per item | `finalize_item`, per item |
| Whole-catalog validation | `save()` → `validate_all()` | `save()` → `validate_all()` |
| STAC `license` | `CC-BY-4.0` | `other` + licence link |
| Current outcome | ✅ valid, written | ✅ valid, written (24 items) |
| Typical run time | several minutes (network + sleeps) | seconds (one HTTP request) |

### Output tree

```mermaid
flowchart LR
  subgraph SG["data/output/soilgrids/"]
    SC["catalog.json<br/>id = soilgrids_catalog"] --> C1["soilgrids_collection_1000m/<br/>collection.json"]
    SC --> C5["soilgrids_collection_5000m/<br/>collection.json"]
    C1 --> I1["14 × {collection_id}_item_{var}/<br/>{id}.json"]
    C5 --> I5["14 × {collection_id}_item_{var}/<br/>{id}.json"]
  end
  subgraph BO["data/output/bio_oracle/"]
    BC["catalog.json<br/>id = bio_oracle_catalog"] --> BCol["bio_oracle_collection/<br/>collection.json"]
    BCol --> BI["24 × {item_id}/{item_id}.json<br/>(e.g. 'topographic_slope/…')"]
  end
```

## Notes on the flow

- **Exit codes:**

  | Code | Meaning |
  |---|---|
  | 0 | success; the catalog was validated and written |
  | 1 | any exception during the conversion: network, missing EML key, parser without `DATASET_UUID`/`CATALOG_ID`, duplicate item id, invalid STAC, unwritable output path |
  | 2 | argparse: missing `-o` or `-t`, or `-t` not one of `soilgrids`, `bio_oracle` |

- **Validation happens twice:** each item is checked in `finalize_item` as soon as it's built, and the whole tree, collections included, is checked again in `save()` before anything is written.
- **Network calls:**
  - SoilGrids: 1 GeoNetwork request, plus 14 variables × 7 bands × 2 resolutions = 196 remote GeoTIFF opens. 38 fail as expected, and the 158 that succeed are each followed by a 2 s sleep.
  - Bio-Oracle: 1 GeoNetwork request only.
  - Both: the JSON schemas are downloaded once per run for validation.
- **Repeated work:** `load_context()` queries the dataset and computes attributes, dates and `extra_fields` once per run. SoilGrids recomputes everything in `build_collection` (title, licence, keywords, providers, extents) for each resolution.
- **Errors:** a missing or duplicated value in the GeoNetwork record raises `MetadataError` (`src/misc/errors.py`, a `ValueError`); an HTTP error from GeoNetwork raises `requests.HTTPError`; an unexpected SoilGrids file name raises `ValueError`. All end in `main()`'s `except Exception` → exit 1.
- **Item ids:** generated with `make_id()`, so they are lower case and contain no spaces. `convert()` stops with a `ValueError` if two variables of a collection give the same id. `catalog.save()` never deletes files: after an id change, delete the old output directory before re-running, or the old item folders stay on disk (unlinked).
- **Keyword order:** `get_keywords` removes duplicates with `dict.fromkeys`, which keeps the first occurrence: GeoNetwork keywords first, then the parser's keywords. The output is byte-identical from one run to the next.
- **Removed:** the unused `steps()` and stubs (step 1); helpers with no caller in `misc/utils.py` and `soilgrids/utils.py`, and the empty `bio_oracle/utils.py` (step 8); both parsers' `convert()` and `create_item()`, the wrapper dicts, `SoilgridsUtils.create_item_from_rasters` and `Utils.create_asset_from` (steps 5 and 6).
