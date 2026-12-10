# soilgrids has an uuid of 8315df49-bde3-4138-8f71-9b722f3afd06
import argparse
import logging
import json

from src.misc.geonetwork.utils import Utils as Geonetwork_Utils

# setup logging
logging.basicConfig(level=logging.DEBUG, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# parser for arguments
parser = argparse.ArgumentParser(
    prog='geonetwork query',
    description='extract relevant data from a geonetwork catalogue')
# setup arguments
parser.add_argument('-d', '--uuid', required=True, help="uuid for dataset")
# parse arguments
args = parser.parse_args()

try:
    extractor = Geonetwork_Utils.get_extraction_instance()
    dataset = extractor.query_dataset(uuid=args.uuid)
    print(json.dumps(dataset))
except Exception as e:
    logger.exception(f"global exception: {str(e)}")
