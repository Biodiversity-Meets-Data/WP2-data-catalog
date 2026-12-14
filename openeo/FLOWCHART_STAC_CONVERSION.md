# STAC conversion flow: `-t soilgrids` and `-t bio_oracle`

> These flowcharts describe the code as of commit `bcb864f` ("ai refactoring, step 3": keyword order) plus the uncommitted step 4 (`load_context` / `DatasetContext`), 2026-12-14.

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
   - [item properties and `finalize_item`](#5-item-helpers-shared)
   - [`build_collection`](#6-build_collection-shared)
   - [providers](#7-providers-extracted-from-the-eml-shared)
   - [`save`](#8-save-validate-then-write-shared)
3. SoilGrids: [per-resolution loop](#9-soilgrids-per-resolution-loop), [per-variable loop](#10-soilgrids-per-variable-loop-building-one-item)
4. Bio-Oracle: [convert()](#11-bio-oracle-convert), [per-attribute loop](#12-bio-oracle-per-attribute-loop-building-one-item)
5. [Side-by-side comparison and output](#13-side-by-side-comparison)

Legend: boxes marked **(base)** are methods of `ParserInterface` (`src/parser_interface.py`), used by both parsers.

## 1. Overview: both datasources

```mermaid
flowchart TD
  A["stac_conversion_entry_point.py<br/>logging.basicConfig + argparse<br/>-o output_path, -t type"] --> A0{"-o and -t given ?"}
  A0 -- "no" --> AX["argparse error<br/>exit code 2"]
  A0 -- "yes" --> B{"args.type ?"}
  B -- "soilgrids" --> CS["SoilgridsParser(arguments=args)<br/><i>see §2</i>"]
  B -- "bio_oracle" --> CB["BioOracleParser(arguments=args)<br/><i>see §2</i>"]
  B -- "other" --> ERR["raise Exception<br/>incorrect datasource type"]
  CS --> D["converter.run() (base)<br/>log 'start', record start time"]
  CB --> D
  D --> E{"which convert() ?"}

  E -- "soilgrids" --> S1["ctx = load_context() (base)<br/>GeoNetwork query, attributes, dates,<br/>extra_fields, EML bbox/geometry<br/><i>see §3, §4</i>"]
  S1 --> S2["create_catalog() (base)<br/>id = CATALOG_ID = 'soilgrids_catalog'"]
  S2 --> S4{{"for resolution in ['1000', '5000']<br/><i>see §9</i>"}}
  S4 --> S5{{"for 14 variables<br/>remote GeoTIFFs → Item + assets<br/>→ finalize_item<br/><i>see §10</i>"}}
  S5 --> S6["build_collection (base)<br/><i>see §6</i>"]
  S6 --> S4
  S4 -- "done" --> SAVE

  E -- "bio_oracle" --> B1["ctx = load_context() (base)<br/>GeoNetwork query, attributes, dates,<br/>extra_fields, EML bbox/geometry<br/><i>see §3, §4</i>"]
  B1 --> B2["create_catalog() (base)<br/>id = CATALOG_ID = 'bio_oracle_catalog'<br/><i>see §11</i>"]
  B2 --> B3{{"for each EML attribute (24)<br/>Item without assets → finalize_item<br/><i>see §12</i>"}}
  B3 --> B4["build_collection (base)<br/><i>see §6</i>"]
  B4 --> SAVE

  SAVE["save(catalog) (base)<br/>normalize_hrefs → validate_all → save<br/><i>see §8</i>"] --> H["run(): log 'end in elapsed'<br/>exit code 0"]

  ERR --> X["except Exception:<br/>logger.exception('global exception ...')<br/>sys.exit(1)"]
  S1 -. "any exception" .-> X
  B1 -. "any exception" .-> X
  S5 -. "invalid item" .-> X
  B3 -. "invalid item" .-> X
  SAVE -. "invalid catalog / collection / item<br/>(nothing written)" .-> X
```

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
  F --> G{"status_code == 200 ?<br/>check_http_response"}
  G -- "no" --> GX["raise Exception"]
  G -- "yes" --> H["response.json()"]
  H --> I["Utils.check_key('dataset', json)"]
  I --> J["check_dataset: keys must exist<br/>project, creator, contact, metadataProvider,<br/>methods, keywordSet, licensed"]
  J --> K["return dataset (EML dict)"]
  I -. "missing key" .-> GX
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
  B1 --> B2["parse_attributes → dict keyed by attributeName<br/>(duplicate name → Exception)"]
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

## 5. Item helpers (shared)

```mermaid
flowchart LR
  subgraph P["build_item_properties(extra_fields, variable, attributes) (base)"]
    direction TB
    P1["properties = extra_fields.copy()<br/>(sci:citation, sci:doi, proj:code)"] --> P2["properties[VARIABLE_KEY] = variable"]
    P2 --> P3{"attributes[variable].attributeStandardUnit<br/>non-empty ?"}
    P3 -- "yes" --> P4["properties.unit = unit"]
    P3 -- "no (missing or [])" --> P5["no unit"]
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

## 9. SoilGrids: per-resolution loop

```mermaid
flowchart TD
  X["ctx = load_context() (base, §4)<br/>extra_fields, attributes and dates<br/>computed once, before the loop"] --> A
  A{{"for resolution in ['1000', '5000']"}} --> B["create_collection_id({resolution})<br/>'soilgrids_collection_{resolution}m'"]
  B --> V{{"for variable_name in 14 variables<br/><i>see §10</i>"}}
  V --> V
  V -- "done → items list (None skipped)" --> K["added_keywords =<br/>['soilgrids', 'aggregated', resolution] + variables"]
  K --> BC["build_collection(ctx.dataset, collection_id, items,<br/>added_keywords, ctx.extra_fields) (base)<br/><i>see §6</i>"]
  BC --> AD["catalog.add_child(collection)"]
  AD --> A
  A -- "done" --> S["save(catalog) (base)<br/><i>see §8</i>"]
```

## 10. SoilGrids: per-variable loop, building one Item

```mermaid
flowchart TD
  A{{"for variable_name"}} --> B["SoilgridsUtils.generate_entries(resolution, [variable_name])"]
  B --> B1["generate_urls × 7 band names<br/>0-5, 5-15, 15-30, 30-60, 60-100, 100-200, 0-30 cm"]
  B1 --> B2["url = files.isric.org/soilgrids/latest/data_aggregated/<br/>{res}m/{var}/{var}_{band}_mean_{res}.tif"]
  B2 --> B3["entries: {href, title = file stem, resolution}"]
  B3 --> C["create_item_id({collection_id, variable_name})<br/>'{collection_id}_item_{variable_name}'"]
  C --> D["build_item_properties(ctx.extra_fields, variable_name, ctx.attributes) (base)<br/><i>see §5</i>"]
  D --> E["Parser.create_item(wrapper)<br/>check_key on all fields<br/>(dates already datetimes, from ctx)"]
  E --> F["SoilgridsUtils.create_item_from_rasters"]
  F --> G["extract_from_urls(hrefs, self.BBOX_CRS = 'EPSG:4326')"]
  G --> G1{{"for each url"}}
  G1 --> G2["rasterio.open(url) (remote GeoTIFF)"]
  G2 -- "ok" --> G3["transform_bounds(src.crs → EPSG:4326)<br/>→ shapely box, append<br/>time.sleep(2)"]
  G2 -- "RasterioIOError" --> G4["log 'CANNOT OPEN url'<br/>append to missing"]
  G3 --> G1
  G4 --> G1
  G1 -- "done" --> G5["unary_union(boxes) → geometry, bbox"]
  G5 --> H{"all urls missing ?"}
  H -- "yes" --> H1["return None<br/>→ warning 'no item for {variable}'"]
  H -- "no" --> I["GlobalUtils.create_simple_item<br/>id, bbox, geometry, datetime, start/end,<br/>properties; extensions eo, proj, raster, sci"]
  I --> J{{"for each entry not in missing"}}
  J --> J1["extract_band_from_name(title)<br/>split '_' → must be 4 tokens, band known"]
  J1 --> J2["create_asset_from(entry)<br/>href, title, GeoTIFF, roles=['data']"]
  J2 --> J3["item.add_asset(title, asset)"]
  J3 --> J4["EOExtension: eo:bands = [band_name]"]
  J4 --> J5{"variable_name in attributes ?"}
  J5 -- "yes" --> J6["RasterExtension: raster:bands = [unit]"]
  J5 -- "no" --> J
  J6 --> J
  J -- "done" --> K["finalize_item(item) (base)<br/>3 via links + item.validate()<br/><i>see §5</i>"]
  K --> M["items.append(item)"]
  H1 --> A
  M --> A
```

## 11. Bio-Oracle: convert()

```mermaid
flowchart TD
  A["BioOracleParser.convert()<br/>bio_oracle/parser.py"] --> C["ctx = self.load_context() (base)<br/>24 attributes, dates as datetimes,<br/>extra_fields (proj:code = EPSG:4326),<br/>EML bbox + geometry<br/><i>see §4</i>"]
  C --> D["create_catalog() (base)<br/>id = description = CATALOG_ID"]
  D --> O{{"for attribute in ctx.attributes<br/><i>see §12</i>"}}
  O --> O
  O -- "done → items list" --> P["build_collection(ctx.dataset, 'bio_oracle_collection', items,<br/>attribute names, ctx.extra_fields) (base)<br/><i>see §6</i>"]
  P --> R["catalog.add_child(collection)"]
  R --> S["save(catalog) (base)<br/><i>see §8</i><br/>license = 'other' (see §6)"]
```

## 12. Bio-Oracle: per-attribute loop, building one Item

```mermaid
flowchart TD
  A{{"for attribute in ctx.attributes"}} --> B["build_item_properties(ctx.extra_fields, attribute, ctx.attributes) (base)<br/>bio_oracle:variable = attribute<br/>unit only if non-empty (6 attributes have none)"]
  B --> E["create_item_id({variable_name: attribute})<br/>→ attribute name as-is<br/>e.g. 'tas', 'Topographic slope'"]
  E --> F["BioOracleParser.create_item(wrapper)<br/>dates, bbox, geometry from ctx<br/>check_key on all fields"]
  F --> G["Utils.create_simple_item<br/>same bbox + geometry for every item (EML coverage)<br/>extensions eo, proj, raster, sci"]
  G --> H["finalize_item(item) (base)<br/>1 via link (GeoNetwork record) + item.validate()<br/>no assets"]
  H --> I["items.append(item)"]
  I --> A
```

## 13. Side-by-side comparison

| Step | `-t soilgrids` | `-t bio_oracle` |
|---|---|---|
| Parser definition | class attributes `DATASET_UUID`, `CATALOG_ID`, `PROJ_CODE`, `SOURCE_URLS`, `BBOX_CRS` | class attributes `DATASET_UUID`, `CATALOG_ID`, `PROJ_CODE` |
| GeoNetwork uuid | `8315df49-…` | `751bbbe1-…` |
| Catalog id | `soilgrids_catalog` | `bio_oracle_catalog` |
| Collections | 2: `soilgrids_collection_1000m` and `_5000m` | 1: `bio_oracle_collection` |
| Items | 14 per collection (hard-coded variable list) | 1 per EML attribute (24) |
| Item id | `{collection_id}_item_{variable}` | the attribute name (may contain spaces) |
| Item geometry/bbox | from remote raster bounds, reprojected to EPSG:4326 | EML bounding box, the same for all items |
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
    BCol --> BI["24 × {attribute}/{attribute}.json<br/>(e.g. 'Topographic slope/…')"]
  end
```

## Notes on the flow

- **Exit codes:**

  | Code | Meaning |
  |---|---|
  | 0 | success; the catalog was validated and written |
  | 1 | any exception: network, missing EML key, unknown `-t`, parser without `DATASET_UUID`/`CATALOG_ID`, invalid STAC |
  | 2 | argparse: missing `-o` or `-t` |

- **Validation happens twice:** each item is checked in `finalize_item` as soon as it's built, and the whole tree, collections included, is checked again in `save()` before anything is written.
- **Network calls:**
  - SoilGrids: 1 GeoNetwork request, plus 14 variables × 7 bands × 2 resolutions = 196 remote GeoTIFF opens. 38 fail as expected, and the 158 that succeed are each followed by a 2 s sleep.
  - Bio-Oracle: 1 GeoNetwork request only.
  - Both: the JSON schemas are downloaded once per run for validation.
- **Repeated work:** `load_context()` queries the dataset and computes attributes, dates and `extra_fields` once per run. SoilGrids recomputes everything in `build_collection` (title, licence, keywords, providers, extents) for each resolution.
- **Keyword order:** `get_keywords` removes duplicates with `dict.fromkeys`, which keeps the first occurrence: GeoNetwork keywords first, then the parser's keywords. The output is byte-identical from one run to the next.
- **Removed:** the unused `steps()` and the stubs `create_keywords`, `create_license`, `create_items`, `get_attributes` are gone from `ParserInterface`.
