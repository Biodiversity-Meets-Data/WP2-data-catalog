import logging
from datetime import datetime
from typing import Any

from pystac import Extent, Provider, ProviderRole, Link, Asset, Item, Collection, Catalog
from pystac.extensions.eo import Band, EOExtension
from pystac.extensions.raster import RasterBand, RasterExtension

from src.misc.constants import Constants
from src.misc.errors import MetadataError

logger = logging.getLogger(__name__)


class Utils:
    """shared code, should be independent of the data source"""

    @staticmethod
    def create_catalog(catalog_id: str, description: str) -> Catalog:
        logger.info(f"creating catalog {catalog_id}")
        catalog = Catalog(id=catalog_id, description=description)

        return catalog

    @staticmethod
    def create_collection(collection_id: str,
                          title: str,
                          description: str,
                          extent: Extent,
                          license: str,
                          keywords: list[str] | None = None,
                          providers: list[Provider] | None = None,
                          extra_fields: dict[str, Any] | None = None) -> Collection:
        logger.info(f"creating collection {collection_id}")
        collection = Collection(id=collection_id,
                                title=title,
                                description=description,
                                extent=extent,
                                license=license,
                                keywords=keywords,
                                providers=providers,
                                stac_extensions=[
                                    "https://stac-extensions.github.io/scientific/v1.0.0/schema.json",
                                    "https://stac-extensions.github.io/projection/v2.0.0/schema.json"
                                ],
                                extra_fields=extra_fields)

        return collection

    @staticmethod
    def create_simple_item(item_id: str, bbox: list[float | int], date_time: datetime, start_datetime: datetime,
                           end_datetime: datetime, geometry, properties) -> Item:
        logger.info(f"creating simple item {item_id}")
        item = Item(id=item_id,
                    bbox=bbox,
                    datetime=date_time,
                    start_datetime=start_datetime,
                    end_datetime=end_datetime,
                    geometry=geometry,
                    properties=properties,
                    stac_extensions=[
                        "https://stac-extensions.github.io/eo/v1.1.0/schema.json",
                        "https://stac-extensions.github.io/projection/v2.0.0/schema.json",
                        "https://stac-extensions.github.io/raster/v1.1.0/schema.json",
                        "https://stac-extensions.github.io/scientific/v1.0.0/schema.json",

                    ])

        return item

    @staticmethod
    def add_data_asset(item: Item, key: str, href: str, title: str, media_type: str,
                       band_name: str, attribute: dict | None) -> Asset:
        """add one data file to an item, with eo:bands and, if the variable has an EML attribute, raster:bands (unit)"""
        asset = Utils.create_asset(href=href, title=title, media_type=media_type)
        item.add_asset(key, asset)
        EOExtension.ext(asset, add_if_missing=True).apply(bands=Utils.create_bands([band_name]))

        if attribute is not None:
            RasterExtension.ext(asset, add_if_missing=True).apply(bands=[Utils.create_raster_band(attribute)])

        return asset

    @staticmethod
    def create_asset(href: str, title: str, media_type: str) -> Asset:
        """
        @todo add roles=["data"]
        :param href:
        :param title:
        :param media_type:
        :return:
        """
        logger.info(f"creating asset {href}")
        asset = Asset(
            href=href,
            title=title,
            media_type=media_type,
            roles=["data"]
        )

        return asset

    @staticmethod
    def create_bands(band_names) -> list[Band]:
        bands = list()

        for band_name in band_names:
            bands.append(Band.create(name=band_name, description=band_name))

        return bands

    @staticmethod
    def create_raster_band(wrapper: dict) -> RasterBand:
        """it seems it is the only way to set a unit"""
        unit = Utils.check_key(Constants.attribute_standard_unit_key, wrapper)
        band = RasterBand.create(unit=unit)

        return band

    @staticmethod
    def create_link(rel: str, href: str, type: str, title: str) -> Link:
        logger.info(f"creating link {href}")
        link = Link(rel=rel, target=href, media_type=type, title=title)

        return link

    @staticmethod
    def create_provider(name: str,
                        url: str | None = None,
                        roles: list[ProviderRole] | None = None,
                        email: str | None = None) -> Provider:
        logger.info(f"creating provider {name}")
        extra_fields = None

        if email is not None:
            extra_fields = {Constants.email_key: email}

        provider = Provider(name=name, url=url, roles=roles, extra_fields=extra_fields)

        return provider

    @staticmethod
    def check_key(key, wrapper: dict):
        if key not in wrapper:
            found = ", ".join(sorted(map(str, wrapper))) if isinstance(wrapper, dict) else type(wrapper).__name__
            raise MetadataError(f"missing key '{key}' in GeoNetwork record (found: {found or 'none'})")

        return wrapper[key]
