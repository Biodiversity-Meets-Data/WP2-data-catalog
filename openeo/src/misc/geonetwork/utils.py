import logging

from src.misc.geonetwork.constants import Constants as Geonetwork_Constants

logger = logging.getLogger(__name__)


class Utils:
    @staticmethod
    def get_extraction_instance():
        """get specific instance based on argument"""
        logging.info(f"get extraction instance")
        # lazy import here to prevent circular import
        from src.misc.geonetwork.extraction_eml import ExtractionEML

        return ExtractionEML()

    @staticmethod
    def build_catalog_url(uuid: str):
        """builds url for geonetwork dataset, determined by its uuid"""
        return Geonetwork_Constants.geonetwork_base_url + Geonetwork_Constants.geonetwork_query_path + uuid + Geonetwork_Constants.geonetwork_query_path_format
