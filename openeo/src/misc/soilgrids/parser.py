import logging

from src.parser_interface import ParserInterface, DatasetContext, CollectionSpec, Footprint, AssetSpec
from src.misc.constants import Constants
from src.misc.soilgrids.constants import Constants as SoilgridsConstants
from src.misc.soilgrids.utils import Utils as SoilgridsUtils

logger = logging.getLogger(__name__)


class Parser(ParserInterface):
    DATASET_UUID = SoilgridsConstants.soilgrids_dataset_uuid
    CATALOG_ID = SoilgridsConstants.catalog_id
    PROJ_CODE = Constants.HOMOLOSINE_CODE       # native CRS of the rasters -> proj:code
    SOURCE_URLS = (SoilgridsConstants.isric_base_url, SoilgridsConstants.soilgrids_base_url)
    BBOX_CRS = Constants.DEFAULT_PROJECTION     # CRS that item bbox/geometry are reprojected to (EPSG:4326)

    def collection_specs(self, ctx: DatasetContext) -> list[CollectionSpec]:
        """one collection per resolution"""
        return [CollectionSpec(collection_id=SoilgridsUtils.create_collection_id(resolution),
                               keywords=["soilgrids", "aggregated", resolution] + SoilgridsConstants.VARIABLE_NAMES,
                               params={Constants.resolution_key: resolution})
                for resolution in SoilgridsConstants.RESOLUTIONS]

    def variables(self, ctx: DatasetContext, spec: CollectionSpec) -> list[str]:
        return SoilgridsConstants.VARIABLE_NAMES

    def create_item_id(self, spec: CollectionSpec, variable: str) -> str:
        return SoilgridsUtils.create_item_id(collection_id=spec.collection_id, variable_name=variable)

    def locate(self, ctx: DatasetContext, spec: CollectionSpec, variable: str) -> Footprint | None:
        """bbox/geometry from the GeoTIFFs that can be opened (one per depth), one asset per file"""
        entries = SoilgridsUtils.generate_entries(resolution=spec.params[Constants.resolution_key],
                                                  variable_names=[variable])
        hrefs = [entry[Constants.href_key] for entry in entries]
        geometry, bbox, missing_urls = SoilgridsUtils.extract_from_urls(hrefs, self.BBOX_CRS)

        if len(missing_urls) == len(entries):
            return None

        assets = []

        for entry in entries:
            href = entry[Constants.href_key]

            if href in missing_urls:
                logger.warning(f"skipping {href}")
                continue

            title = entry[Constants.title_key]
            assets.append(AssetSpec(key=title,
                                    href=href,
                                    title=title,
                                    band_name=SoilgridsUtils.extract_band_from_name(
                                        file_name=title, known_bands=SoilgridsConstants.band_names)))

        return Footprint(bbox=bbox, geometry=geometry, assets=assets)
