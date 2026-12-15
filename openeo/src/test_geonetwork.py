# soilgrids has an uuid of 8315df49-bde3-4138-8f71-9b722f3afd06
import argparse
import logging
import json
import sys

from src.misc.geonetwork.utils import Utils as Geonetwork_Utils

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    """print the EML dataset of a GeoNetwork record as JSON; returns the exit code"""
    logging.basicConfig(level=logging.DEBUG, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    parser = argparse.ArgumentParser(
        prog='geonetwork query',
        description='extract relevant data from a geonetwork catalogue')
    parser.add_argument('-d', '--uuid', required=True, help="uuid for dataset")
    args = parser.parse_args(argv)

    try:
        dataset = Geonetwork_Utils.get_extraction_instance().query_dataset(uuid=args.uuid)
        print(json.dumps(dataset))
    except Exception as e:
        logger.exception(f"global exception: {str(e)}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
