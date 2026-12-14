import logging

from pystac import Item

from src.parser_interface import ParserInterface
from src.misc.bio_oracle.constants import Constants as BioOracleConstants
from src.misc.utils import Utils
from src.misc.constants import Constants

logger = logging.getLogger(__name__)


class Parser(ParserInterface):
    DATASET_UUID = BioOracleConstants.dataset_id
    CATALOG_ID = BioOracleConstants.catalog_id
    PROJ_CODE = Constants.WGS84_CODE

    def convert(self):
        ctx = self.load_context()

        # create top to bottom
        catalog = self.create_catalog()
        items = list()

        for attribute in ctx.attributes:
            properties = self.build_item_properties(ctx.extra_fields, attribute, ctx.attributes)

            item = self.create_item(wrapper={
                Constants.item_id_key: self.create_item_id({Constants.variable_name_key: attribute}),
                Constants.begin_date_key: ctx.start,
                Constants.end_date_key: ctx.end,
                Constants.datetime_key: ctx.date_time,
                Constants.properties_key: properties,
                Constants.bbox_key: ctx.bbox,
                Constants.geometry_key: ctx.geometry
            })
            items.append(item)

        collection = self.build_collection(ctx.dataset, self.create_collection_id({}), items,
                                           list(ctx.attributes.keys()), ctx.extra_fields)
        catalog.add_child(collection)
        self.save(catalog)

    def create_item(self, wrapper: dict) -> Item | None:
        item_id = Utils.check_key(Constants.item_id_key, wrapper)
        date_time = Utils.check_key(Constants.datetime_key, wrapper)
        start_datetime = Utils.check_key(Constants.begin_date_key, wrapper)
        end_datetime = Utils.check_key(Constants.end_date_key, wrapper)
        bbox = Utils.check_key(Constants.bbox_key, wrapper)
        geometry = Utils.check_key(Constants.geometry_key, wrapper)
        properties = Utils.check_key(Constants.properties_key, wrapper)

        item = Utils.create_simple_item(item_id=item_id,
                                        date_time=date_time,
                                        start_datetime=start_datetime,
                                        end_datetime=end_datetime,
                                        bbox=bbox,
                                        geometry=geometry,
                                        properties=properties)

        return self.finalize_item(item)

    def create_collection_id(self, wrapper: dict) -> str:
        return BioOracleConstants.collection_id

    def create_item_id(self, wrapper: dict) -> str:
        return Utils.check_key(Constants.variable_name_key, wrapper)
