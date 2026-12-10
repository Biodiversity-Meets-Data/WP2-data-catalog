import logging
from datetime import datetime

from pystac import CatalogType, Item

from src.parser_interface import ParserInterface
from src.misc.constants import Constants
from src.misc.soilgrids.constants import Constants as SoilgridsConstants
from src.misc.soilgrids.utils import Utils as SoilgridsUtils
from src.misc.utils import Utils

logger = logging.getLogger(__name__)


class Parser(ParserInterface):
    def __init__(self, arguments):
        super().__init__(arguments,
                         [SoilgridsConstants.isric_base_url, SoilgridsConstants.soilgrids_base_url],
                         SoilgridsConstants.soilgrids_dataset_uuid)
        self.projection = Constants.DEFAULT_PROJECTION

    def manage_arguments(self, arguments):
        pass

    def convert(self):
        """
        main function with the top-level steps:
        - Catalog/Collections/Items creation
        - associate Items and Collection, Collection and Catalog,
        - normalize and save
        """
        # TODO: add geometry
        extractor = self.get_extractor()
        dataset = self.query_dataset(uuid=self.DATASET_UUID)

        # create top to bottom
        catalog = Utils.create_catalog(SoilgridsConstants.catalog_id, SoilgridsConstants.catalog_id)

        # resolutions = [Soilgrids_Constants.RESOLUTION_1000]
        resolutions = SoilgridsConstants.RESOLUTIONS

        # variable_names = [Soilgrids_Constants.BDOD_VALUE, Soilgrids_Constants.SAND_VALUE]
        variable_names = SoilgridsConstants.VARIABLE_NAMES
        attributes = extractor.extract_attributes(dataset)
        start_datetime, end_datetime, date_time = self.get_dates(dataset)

        for resolution in resolutions:
            items = list()
            # collection id
            collection_id = self.create_collection_id({Constants.resolution_key: resolution})
            extra_fields = self.get_extra_fields(dataset, Constants.HOMOLOSINE_CODE)

            for variable_name in variable_names:
                entries = SoilgridsUtils.generate_entries(resolution=resolution, variable_names=[variable_name])
                item_id = self.create_item_id({
                    Constants.collection_id_key: collection_id,
                    Constants.variable_name_key: variable_name
                })

                properties = self.build_item_properties(extra_fields, variable_name, attributes)

                item = self.create_item({
                    Constants.properties_key: properties,
                    Constants.attributes_key: attributes,
                    Constants.entries_key: entries,
                    Constants.item_id_key: item_id,
                    Constants.variable_name_key: variable_name,
                    Constants.begin_date_key: start_datetime,
                    Constants.end_date_key: end_datetime,
                    Constants.datetime_key: date_time
                })

                if item is not None:
                    items.append(item)

            # collection level
            added_keywords = list(("soilgrids", "aggregated", resolution)) + variable_names
            collection_keywords = self.get_keywords(dataset=dataset, keywords=added_keywords)
            # license name and url
            collection_license_name, license_url = self.get_collection_license(dataset)
            collection_license_link = Utils.create_link(rel="license",
                                                        href=license_url,
                                                        type="text/html",
                                                        title=collection_license_name)
            # many providers
            collection_providers = self.get_providers(dataset)
            # wrapper for title and description
            collection_title, collection_description = self.get_collection_title(dataset)
            # gather extents
            collection_extent = self.get_extents(dataset=dataset)

            soilgrids_collection = self.create_collection(collection_id=collection_id,
                                                           title=collection_title,
                                                           description=collection_description,
                                                           extent=collection_extent,
                                                           license=collection_license_name,
                                                           keywords=collection_keywords,
                                                           providers=collection_providers,
                                                           extra_fields=extra_fields)

            # absolute links
            links = self.create_links()
            soilgrids_collection.add_links(links)

            # add bottom to top
            soilgrids_collection.add_items(items)
            soilgrids_collection.add_link(collection_license_link)
            catalog.add_child(soilgrids_collection)

        # top_catalog.describe()
        catalog.normalize_and_save(root_href=self.output_path, catalog_type=CatalogType.SELF_CONTAINED)

    def create_collection_id(self, wrapper: dict) -> str:
        resolution = Utils.check_key(Constants.resolution_key, wrapper)

        return SoilgridsUtils.create_collection_id(resolution)

    def create_item_id(self, wrapper: dict) -> str:
        collection_id = Utils.check_key(Constants.collection_id_key, wrapper)
        variable_name = Utils.check_key(Constants.variable_name_key, wrapper)

        return SoilgridsUtils.create_item_id(collection_id=collection_id, variable_name=variable_name)

    def create_item(self, wrapper: dict) -> Item | None:
        variable_name = Utils.check_key(Constants.variable_name_key, wrapper)
        item_id = Utils.check_key(Constants.item_id_key, wrapper)
        entries = Utils.check_key(Constants.entries_key, wrapper)
        attributes = Utils.check_key(Constants.attributes_key, wrapper)
        properties = Utils.check_key(Constants.properties_key, wrapper)
        start_datetime = datetime.fromisoformat(Utils.check_key(Constants.begin_date_key, wrapper))
        end_datetime = datetime.fromisoformat(Utils.check_key(Constants.end_date_key, wrapper))
        date_time = datetime.fromisoformat(Utils.check_key(Constants.datetime_key, wrapper))

        item = SoilgridsUtils.create_item_from_rasters(variable_name,
                                                       item_id=item_id,
                                                       entries=entries,
                                                       projection=self.projection,
                                                       attributes=attributes,
                                                       properties=properties,
                                                       date_time=date_time,
                                                       start_datetime=start_datetime,
                                                       end_datetime=end_datetime)

        if item is None:
            logger.warning(f"no item for {variable_name}")
        else:
            links = self.create_links()
            item.add_links(links)

        return item
