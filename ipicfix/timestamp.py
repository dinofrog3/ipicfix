
from dataclasses import dataclass
import datetime as dt

@dataclass(frozen=True)
class Timestamp:
    datetime: dt.datetime | None = None # stores the *naive datetime* - that is with no timezone included in the datetime object!
    timezone: dt.timezone | None = None


    def __post_init__(self):
        if self.datetime is not None and self.datetime.tzinfo is not None:
            raise ValueError(f"datetime must not contain timezone, got: {self.datetime}")


    def __str__(self):
        datetime_str = self.datetime_str() if self.datetime else "????:??:?? ??:??:??"
        timezone_str = self.timezone_str() if self.timezone else "[+-]??:??"
        return f"{datetime_str}{timezone_str}"


    def __repr__(self):
        return self.__str__()


    def is_complete(self) -> bool:
        return self.datetime is not None and self.timezone is not None


    def timezone_str(self) -> str | None:
        if self.timezone is None:
            return None
        else:
            offset = self.timezone.utcoffset(None)
            total_minutes = int(offset.total_seconds() // 60)

            sign = '+' if total_minutes >= 0 else '-'
            total_minutes = abs(total_minutes)
            hours, minutes = divmod(total_minutes, 60)

            return f"{sign}{hours:02d}:{minutes:02d}"


    def datetime_str(self) -> str | None:
        return self.datetime.strftime("%Y:%m:%d %H:%M:%S") if self.datetime else None


    def utc_datetime_str(self) -> str | None:
        if not self.is_complete():
            return None
        offset = self.timezone.utcoffset(None)
        utc_datetime = self.datetime - offset
        return utc_datetime.strftime("%Y:%m:%d %H:%M:%S")


def parse_csv_timestamp(datetime_str: str) -> Timestamp:
    """
    Args:
        datetime_str:   '<Weekday> <Month> <Day>, <Year> <Hours:Minutes> <AM/PM> GMT' 
                        eg 'Tuesday May 3,2022 6:13 PM GMT'

    Returns:
        Timestamp object

    Raises:
        ValueError if the string doesn't match the expected format, including if timezone is not GMT.
    """
    datetime_str = datetime_str.strip()

    # Split off the trailing timezone token and confirm it's GMT
    tokens = datetime_str.rsplit(' ', 1)
    if len(tokens) != 2 or tokens[1] != 'GMT':
        raise ValueError(f"Expected string to end with 'GMT', got: {datetime_str!r}")

    dt_part = tokens[0]  # e.g. "Tuesday May 3,2022 6:13 PM"

    try:
        datetime = dt.datetime.strptime(dt_part, "%A %B %d,%Y %I:%M %p")
    except ValueError as e:
        raise ValueError(f"Could not parse date/time from: {dt_part!r}") from e

    timezone = dt.timezone.utc

    timestamp_obj = Timestamp(datetime=datetime, timezone=timezone)
    return timestamp_obj


def parse_metadata_timestamp(datetime_str: str | None, timezone_str: str | None) -> Timestamp:
    """
    Args:
        datetime_str:     'YYYY:MM:DD HH:MM:SS' or None
        timezone_str: '+HH:MM' or '-HH:MM' or None

    Returns:
        Timestamp object

    Raises:
        ValueError if either of the strings are not in the expected format.
    """
    datetime = None
    if datetime_str is not None:
        try:
            datetime = dt.datetime.strptime(datetime_str, "%Y:%m:%d %H:%M:%S")
        except ValueError as e:
            raise ValueError(f"Could not parse date from: {datetime_str!r}") from e

    timezone = None
    if timezone_str is not None:
        try:
            sign = timezone_str[0]
            if sign not in ('+', '-'):
                raise ValueError("missing sign")
            hours_str, minutes_str = timezone_str[1:].split(':')
            offset = dt.timedelta(hours=int(hours_str), minutes=int(minutes_str))
            if sign == '-':
                offset = -offset
            timezone = dt.timezone(offset)
        except (ValueError, IndexError) as e:
            raise ValueError(f"Could not parse timezone from: {timezone_str!r}") from e

    timestamp_obj = Timestamp(datetime=datetime, timezone=timezone)
    return timestamp_obj


if __name__ == "__main__":
    # Example usage
    csv_datetime_str = "Tuesday May 3,2022 6:13 PM GMT"
    metadata_datetime_str = "2022:05:03 18:13:20"
    metadatatimezone_str = "+00:00"

    csv_datetime = parse_csv_timestamp(csv_datetime_str)
    print(f"Parsed CSV datetime: {csv_datetime}")

    metadata_datetime = parse_metadata_timestamp(metadata_datetime_str, metadatatimezone_str)
    print(f"Parsed metadata datetime: {metadata_datetime}")

    t = Timestamp()
    print(t)