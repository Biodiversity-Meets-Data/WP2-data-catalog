import logging
import re
from dataclasses import dataclass
from typing import Any

from abc import abstractmethod, ABC
from datetime import datetime

from pystac import Collection, Item, Extent, Provider, SpatialExtent, TemporalExtent, Catalog, CatalogType, Link, \
    RelType, MediaType
from shapely.geometry import box
from shapely.geometry.geo import mapping
from shapely.ops import unary_union

from src.misc.constants import Constants
from src.misc.geonetwork.utils import Utils as GeonetworkUtils
from src.misc.utils import Utils

logger = logging.getLogger(__name__)

# allowed values of the STAC 'license' field: an SPDX id or 'other' (STAC 1.1 collection schema)
STAC_LICENSE_PATTERN = re.compile(r"[\w\-.+]+")


@dataclass(frozen=True)
class DatasetContext:
    """everything read once from the GeoNetwork record, shared by all collections and items"""
    dataset: dict          # EML 'dataset' dict
    attributes: dict       # EML attributes, keyed by attributeName
    start: datetime
    end: datetime
    date_time: datetime    # EML datetime, or end if missing
    extra_fields: dict     # sci:citation, sci:doi, proj:code
    bbox: list[float]      # EML bounding box [W, S, E, N]
    geometry: dict         # EML bounding box as GeoJSON


class ParserInterface(ABC):
    """
    - behavior shared by subclasses: manage commandline arguments -> log -> convert
    - one child class per datasource
    - each child class sets the class attributes below
    """
    DATASET_UUID: str                   # GeoNetwork record of the datasource (required)
    CATALOG_ID: str                     # id and description of the root catalog (required)
    PROJ_CODE: str | None = None        # value of "proj:code"; None leaves it out
    SOURCE_URLS: tuple[str, ...] = ()   # extra rel=via links; the GeoNetwork record link is always added

    def __init__(self, arguments):
        for name in ("DATASET_UUID", "CATALOG_ID"):
            if not getattr(self, name, None):
                raise TypeError(f"{type(self).__name__} must define the class attribute {name}")
        self.VARIABLE_KEY = arguments.type + ":variable"
        self.manage_arguments(arguments)
        self.output_path = arguments.output_path
        self.type = arguments.type

    def manage_arguments(self, arguments):
        """override to validate or derive datasource-specific arguments"""

    def get_extractor(self):
        return GeonetworkUtils.get_extraction_instance()

    def query_dataset(self) -> dict:
        """get the GeoNetwork record of this datasource"""
        return self.get_extractor().query_dataset(uuid=self.DATASET_UUID)

    def load_context(self) -> DatasetContext:
        """query GeoNetwork once and extract the dataset-level values used by every collection and item"""
        dataset = self.query_dataset()
        start, end, date_time = self.get_dates(dataset)

        return DatasetContext(dataset=dataset,
                              attributes=self.get_extractor().extract_attributes(dataset),
                              start=datetime.fromisoformat(start),
                              end=datetime.fromisoformat(end),
                              date_time=datetime.fromisoformat(date_time),
                              extra_fields=self.get_extra_fields(dataset),
                              bbox=self.get_bbox(dataset),
                              geometry=self.get_geometry(dataset))

    @abstractmethod
    def create_item(self, wrapper: dict) -> Item | None: raise NotImplementedError

    @abstractmethod
    def create_collection_id(self, wrapper: dict) -> str: raise NotImplementedError

    @abstractmethod
    def create_item_id(self, wrapper: dict) -> str: raise NotImplementedError

    def get_collection_title(self, dataset) -> tuple[str, str]:
        project = Utils.check_key(Constants.project_key, dataset)

        return self.get_extractor().extract_title_description(project=project)

    def get_collection_license(self, dataset) -> tuple[str, str]:
        return self.get_extractor().extract_license(dataset=dataset)

    def get_keywords(self, dataset, keywords: list[str]) -> list[str]:
        """EML keywords first, then the datasource keywords; duplicates removed, first occurrence kept"""
        extracted_keywords = self.get_extractor().extract_keywords(dataset=dataset)
        all_keywords = extracted_keywords + keywords
        # dict keys are unique and keep insertion order, unlike set(), whose order changes between runs
        return list(dict.fromkeys(all_keywords))

    def get_providers(self, dataset) -> list[Provider]:
        return self.get_extractor().extract_providers(dataset=dataset)

    def get_extra_fields(self, dataset):
        methods = Utils.check_key(Constants.methods_key, dataset)
        first_citation = self.get_extractor().extract_citation(methods=methods[0])
        doi = self.get_extractor().extract_doi(citation=first_citation)
        result = {
            "sci:citation": first_citation,
            "sci:doi": doi
        }

        if self.PROJ_CODE is not None:
            result["proj:code"] = self.PROJ_CODE

        # extra fields
        return result

    def build_item_properties(self, extra_fields: dict, property_value: str, attributes: dict) -> dict:
        properties = extra_fields.copy()
        properties[self.VARIABLE_KEY] = property_value
        unit = attributes.get(property_value, {}).get(Constants.attribute_standard_unit_key)

        if unit:
            properties[Constants.unit_key] = unit

        return properties

    @staticmethod
    def to_stac_license(license_name: str) -> str:
        """
        value for the STAC 'license' field:
        - the source value if it is already a valid id (e.g. 'CC-BY-4.0')
        - otherwise 'other'; the original name and url are kept in the rel=license link
        """
        if STAC_LICENSE_PATTERN.fullmatch(license_name):
            return license_name

        logger.info(f"license '{license_name}' is not an SPDX id, written as 'other' + license link")
        return "other"

    def build_collection(self, dataset: dict, collection_id: str, items: list[Item],
                         extra_keywords: list[str], extra_fields: dict) -> Collection:
        """generated, includes more steps than the previous implementation"""
        title, description = self.get_collection_title(dataset)
        license_name, license_url = self.get_collection_license(dataset)
        collection = self.create_collection(collection_id=collection_id,
                                            title=title,
                                            description=description,
                                            extent=self.get_extents(dataset),
                                            license=self.to_stac_license(license_name),
                                            keywords=self.get_keywords(dataset, extra_keywords),
                                            providers=self.get_providers(dataset),
                                            extra_fields=extra_fields)
        collection.add_link(Utils.create_link(rel="license", href=license_url,
                                              type="text/html", title=license_name))
        collection.add_links(self.create_links())
        collection.add_items(items)

        return collection

    def create_collection(self,
                          collection_id: str,
                          title: str,
                          description: str,
                          extent: Extent,
                          license: str,
                          keywords: list[str] | None = None,
                          providers: list[Provider] | None = None,
                          extra_fields: dict[str, Any] | None = None) -> Collection:
        return Utils.create_collection(collection_id=collection_id,
                                       title=title,
                                       description=description,
                                       extent=extent,
                                       license=license,
                                       keywords=keywords,
                                       providers=providers,
                                       extra_fields=extra_fields)

    def get_dates(self, dataset) -> tuple[str, str, str]:
        """
            - will try to manage missing values
            - currently: if no datetime will use end_date instead
        """
        coverage = Utils.check_key(Constants.coverage_key, dataset)
        temporal = Utils.check_key(Constants.temporal_coverage_key, coverage)[0]
        start_date = Utils.check_key(Constants.begin_date_key, temporal)[0]
        end_date = Utils.check_key(Constants.end_date_key, temporal)[0]

        if Constants.datetime_key in temporal:
            date_time = Utils.check_key(Constants.datetime_key, temporal)[0]
        else:
            date_time = end_date

        return start_date, end_date, date_time

    def get_bounding_coordinates(self, dataset) -> tuple[float, float, float, float]:
        coverage = Utils.check_key(Constants.coverage_key, dataset)
        geographical = Utils.check_key(Constants.geographic_coverage_key, coverage)
        bounding_coordinates = Utils.check_key(Constants.bounding_coordinates_key, geographical)
        west = float(Utils.check_key(Constants.west_bounding_key, bounding_coordinates))
        east = float(Utils.check_key(Constants.east_bounding_key, bounding_coordinates))
        north = float(Utils.check_key(Constants.north_bounding_key, bounding_coordinates))
        south = float(Utils.check_key(Constants.south_bounding_key, bounding_coordinates))

        return west, east, north, south

    def get_extents(self, dataset):
        start_datetime, end_datetime, date_time = self.get_dates(dataset)
        bbox = self.get_bbox(dataset)
        spatial = SpatialExtent(bboxes=[bbox])
        temporal = TemporalExtent(intervals=[[datetime.fromisoformat(start_datetime), datetime.fromisoformat(end_datetime)]])
        extent = Extent(spatial, temporal)

        return extent

    def get_bbox(self, dataset) -> list[float | int]:
        """helper method to directly get ordered values"""
        west, east, north, south = self.get_bounding_coordinates(dataset)

        return [west, south, east, north]

    def get_geometry(self, dataset):
        geometries = []
        west, east, north, south = self.get_bounding_coordinates(dataset)
        geom = box(west, south, east, north)
        geometries.append(geom)
        merged_geom = unary_union(geometries)
        geometry = mapping(merged_geom)

        return geometry

    def create_catalog(self) -> Catalog:
        return Utils.create_catalog(self.CATALOG_ID, self.CATALOG_ID)

    def create_links(self) -> list[Link]:
        urls = [*self.SOURCE_URLS, GeonetworkUtils.build_catalog_url(self.DATASET_UUID)]
        return [Link(rel=RelType.VIA, target=u, media_type=MediaType.HTML) for u in urls]

    def finalize_item(self, item: Item) -> Item:
        """last step for every item: link back to the sources, then check it against the STAC schemas"""
        item.add_links(self.create_links())
        item.validate()

        return item

    def save(self, catalog: Catalog):
        """set the output paths, validate everything, then write to disk"""
        catalog.normalize_hrefs(self.output_path)
        nbr_items = catalog.validate_all()
        logger.info(f"catalog {catalog.id} valid ({nbr_items} items)")
        catalog.save(catalog_type=CatalogType.SELF_CONTAINED)

    @abstractmethod
    def convert(self): raise NotImplementedError

    def run(self):
        logger.info("start")
        start = datetime.now()
        self.convert()
        end = datetime.now()
        elapsed = end - start
        logger.info(f"end in {elapsed}")
