from datetime import datetime, timezone, timedelta

from ipicfix.timestamp import Timestamp
from ipicfix.img import Img, Category


# all UTC offsets that have ever been in use after 1972: (source: trust me bro / Claude)
def _minutes(s: str) -> int:
    """'-03:45' / '+05:30' -> signed integer minutes."""
    s = s.replace("−", "-")
    sign = -1 if s[0] == "-" else 1
    h, m = s.lstrip("+-").split(":")
    return sign * (int(h) * 60 + int(m))

VALID_OFFSETS = frozenset(map(_minutes, """
    -12:00 -11:00 -10:40 -10:30 -10:00 -09:30 -09:00 -08:30 -08:00
    -07:00 -06:00 -05:00 -04:30 -04:00 -03:45 -03:30 -03:00 -02:30
    -02:00 -01:30 -01:00 +00:00 +01:00 +02:00 +03:00 +03:30 +04:00
    +04:30 +05:00 +05:30 +05:45 +06:00 +06:30 +07:00 +07:30 +08:00
    +08:30 +08:45 +09:00 +09:30 +09:45 +10:00 +10:30 +11:00 +11:30
    +12:00 +12:30 +12:45 +13:00 +13:45 +14:00
""".split()))


def is_valid_offset(offset: timedelta) -> bool:
    secs = offset.total_seconds()
    return secs % 60 == 0 and int(secs // 60) in VALID_OFFSETS


def estimate_timezone(metadata_datetime: datetime, csv_datetime: datetime) -> timezone | None:
    """
    Estimate timezone offset by checking the difference between the metadata_datetime and csv_datetime
    Validate that the result is a valid UTC offset.
    If no valid timezone can be estimated, return None
    """
    seconds = timedelta(seconds = metadata_datetime.second)
    offset = metadata_datetime - csv_datetime - seconds
    if is_valid_offset(offset):
        return timezone(offset)

    # if metadata is +-1 second away from a minute change, check if the bordering minute results in valid offset
    # it is rare, but a few such cases have been observed among my images, causing the timezone info to be lost without this check
    if seconds == timedelta(seconds = 59):
        offset_rounded = offset + timedelta(minutes = 1)
    elif seconds == timedelta(seconds = 0):
        offset_rounded = offset - timedelta(minutes = 1)
    else:
        offset_rounded = None

    if offset_rounded and is_valid_offset(offset_rounded):
        return timezone(offset_rounded)

    return None


def calculate_canonical_timestamp(img: Img) -> Timestamp | None:
    """
    Calculate an img's canonical timestamp.

    canonical_timezone priority: 1: metadata_timezone 2: estimated_timezone 3: UTC
    canonical_datetime = csv_datetime + metadata_seconds + timezone_offset
    """
    if img.category == Category.NO_DATA or img.csv_timestamp.datetime == None:
        return None
    contains_timezone = img.metadata_timestamp.timezone != None
    contains_datetime = img.metadata_timestamp.datetime != None

    if contains_timezone:
        canonical_timezone = img.metadata_timestamp.timezone
    elif contains_datetime:
        canonical_timezone = estimate_timezone(metadata_datetime = img.metadata_timestamp.datetime, csv_datetime = img.csv_timestamp.datetime)
    else:
        canonical_timezone = None

    if contains_datetime and canonical_timezone:
        canonical_datetime = img.metadata_timestamp.datetime
    else:
        canonical_datetime = img.csv_timestamp.datetime
        canonical_timezone = timezone.utc

    return Timestamp(datetime = canonical_datetime, timezone = canonical_timezone)






    offset = canonical_timezone.utcoffset(None)

    canonical_datetime = img.csv_timestamp.datetime + seconds + offset
    return Timestamp(datetime = canonical_datetime, timezone = canonical_timezone)
