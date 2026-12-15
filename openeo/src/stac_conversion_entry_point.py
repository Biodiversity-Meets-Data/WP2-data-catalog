import argparse
import logging
import sys

from src.misc.soilgrids.parser import Parser as SoilgridsParser
from src.misc.bio_oracle.parser import Parser as BioOracleParser
from src.misc.datasource_types import DatasourceTypes

logger = logging.getLogger(__name__)

# one parser class per datasource type
PARSERS = {
    DatasourceTypes.SOILGRIDS: SoilgridsParser,
    DatasourceTypes.BIO_ORACLE: BioOracleParser,
}


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='STAC converter',
        description='converts datasets into collection/items, multiple assets per item')
    parser.add_argument('-o', '--output_path', required=True, help="path of the directory that will contain the catalog")
    parser.add_argument('-t', '--type', required=True, choices=DatasourceTypes.list(), help="datasource type")

    return parser


def main(argv: list[str] | None = None) -> int:
    """returns the exit code: 0 success, 1 conversion failed (argparse exits with 2 on bad arguments)"""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    args = build_argument_parser().parse_args(argv)

    try:
        PARSERS[args.type](arguments=args).run()
    except Exception as e:
        logger.exception(f"global exception {str(e)}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
