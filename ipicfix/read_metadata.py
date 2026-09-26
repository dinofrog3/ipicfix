import exiftool
import sys
import json
import re
from pathlib import Path
from importlib import resources


with resources.files("ipicfix.json").joinpath("read_tags.json").open() as file:
    TAG_DICTIONARY = json.load(file)


def read_metadata(path: str | Path) -> dict:
    """
    take path to photo folder, return {filename_1: {tags}, filename_2: {tags}, ...}

    {tags} look like: {EXIF:DateTimeOriginal: xxxx:xx:xx xx:xx:xx, XMP:DateCreated: ... }
    """
    tags_with_dash = [f"-{tag}" for tag in TAG_DICTIONARY]

    path = str(path) # pyexiftool only works with strings or bytes
    with exiftool.ExifTool() as et:
        metadata_list = et.execute_json(*tags_with_dash, path)

    metadata_dict = {}
    for tags in metadata_list:
        filepath = Path(tags.pop("SourceFile"))  # remove SourceFile tag
        filename = filepath.name
        metadata_dict[filename] = tags

    return metadata_dict


def get_offset(tags: dict) -> str | None:
    """
    Look through given dict of metadata tags in the priority defined in read_tags.json.
    Return timezone offset as "[+-]HH:MM", eg "+02:00", or None if no offset (or only UTC offset 'Z') is found among tags.
    """
    for tag in tags.values():
        pos = tag.find("+")
        if pos != -1:
            metadata = tag[pos:]
            if _correct_offset_format(metadata): return metadata
            else: pass
        pos = tag.find("-")
        if pos != -1:
            metadata = tag[pos:]
            if _correct_offset_format(metadata): return metadata
            else: pass
    return None


def get_datetime(tags: dict) -> str | None:
    """
    Look through given dict of metadata tags in the priority defined in read_tags.json. 
    Return "YYYY:MM:DD HH:MM:SS" if both date and time are found and in correct format, else None.
    """
    for tag_name, tag_info in TAG_DICTIONARY.items():
        if tag_name not in tags:
            continue
        match tag_info["type"]:
            case "offset":
                continue
            case "time": # will be handeled by "date" case
                continue
            case "datetime":
                datetime = tags[tag_name][:19]  # "YYYY:MM:DD HH:MM:SS"
                if not _correct_datetime_format(datetime): continue
                else: return datetime
            case "date":
                datetime = _combine_time_from_date(tags, tag_name)
                if not _correct_datetime_format(datetime): continue
                else: return datetime
            case _:
                raise ValueError(f"Unexpected type: {value['type']!r} for tag: {tag_name!r}")
    return None


def _correct_offset_format(offset_str: str) -> bool:
    pattern = re.compile(r"[+-]\d{2}:\d{2}")
    return pattern.fullmatch(offset_str) is not None


def _correct_datetime_format(datetime_str: str | None) -> bool:
    pattern = re.compile(r"\d{4}:\d{2}:\d{2} \d{2}:\d{2}:\d{2}")
    try:
        return pattern.fullmatch(datetime_str) is not None
    except TypeError:
        return False


def _combine_time_from_date(tags: dict, date_tag_name: str) -> str | None:
    """
    find matching "time" tag for a given "date" tag among the given tags

    return:
        "YYYY:MM:DD HH:MM:SS", or
        None if no match is found
    """
    time_tag_name = TAG_DICTIONARY[date_tag_name]["match"]
    try:
        time_string = tags[time_tag_name]
    except KeyError:
        return None  # return None if matching time tag does not exist
    
    date_string = tags[date_tag_name]
    stripped_time_string = time_string[:8]  # HH:MM:SS
    datetime =  f"{date_string} {stripped_time_string}"

    return datetime


if __name__ == "__main__":
    path = sys.argv[1]

    metadata_list = read_metadata(path)

    # filepath = metadata.pop("SourceFile")

    # datetime = _get_datetime(metadata)

    # offset = get_offset(metadata)
    # print(offset)

    for file in metadata_list:
        print("\n")
        for tag, value in file.items():
            print(f"{tag}: {value}")
