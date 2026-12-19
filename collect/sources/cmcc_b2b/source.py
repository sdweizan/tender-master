"""中国移动采购与招标网采集源"""
from collect.domain.source import Channel, Source
from collect.sources.cmcc_b2b.constants import (
    CHANNELS,
    HOME_URL,
    INTERVAL_MINUTES,
    SOURCE_ID,
    SOURCE_NAME,
)

SOURCE = Source(
    id=SOURCE_ID,
    name=SOURCE_NAME,
    home_url=HOME_URL,
    interval_minutes=INTERVAL_MINUTES,
    channels=tuple(Channel(code, name) for code, name in CHANNELS),
    spider="crawl.spiders.cmcc:CmccSpider",
    net="comm",
    net_name="新一代通信网",
)
