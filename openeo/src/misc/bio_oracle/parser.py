import logging

from src.parser_interface import ParserInterface, DatasetContext, CollectionSpec
from src.misc.bio_oracle.constants import Constants as BioOracleConstants
from src.misc.constants import Constants

logger = logging.getLogger(__name__)


class Parser(ParserInterface):
    DATASET_UUID = BioOracleConstants.dataset_id
    CATALOG_ID = BioOracleConstants.catalog_id
    PROJ_CODE = Constants.WGS84_CODE

    def collection_specs(self, ctx: DatasetContext) -> list[CollectionSpec]:
        """a single collection, keywords = the attribute names"""
        return [CollectionSpec(collection_id=BioOracleConstants.collection_id,
                               keywords=list(ctx.attributes.keys()))]

    def variables(self, ctx: DatasetContext, spec: CollectionSpec) -> list[str]:
        """one item per EML attribute"""
        return list(ctx.attributes.keys())

    def create_item_id(self, spec: CollectionSpec, variable: str) -> str:
        """normalised attribute name, e.g. 'Topographic slope' -> 'topographic_slope'"""
        return self.make_id(variable)
