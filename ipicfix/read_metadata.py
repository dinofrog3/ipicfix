import datetime
import json
import re
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import exiftool


with resources.files("ipicfix.json").joinpath("read_tags.json").open() as file:
    TAG_DICTIONARY: dict[str, dict[str, str]] = json.load(file)
    TAG_ORDER = list(TAG_DICTIONARY)


@dataclass(frozen = True)
class Tag:
    unique_name: str    #eg. XMP:Copy1:CreateDate or just XMP:CreateDate
    base_name: str      #eg. XMP:CreateDate
    value: str
    info: dict[str, str]


    @property
    def type(self) -> str:
        return self.info["type"]


    def __init__(self, unique_name, value):
        object.__setattr__(self, "unique_name", unique_name)
        object.__setattr__(self, "base_name", _get_base_name(unique_name))
        object.__setattr__(self, "value", value)
        object.__setattr__(self, "info", TAG_DICTIONARY[self.base_name])


    def __str__(self):
        return f"{self.unique_name}: {self.value}"


    def get_duplicate_index(self):
        """get the duplicate_index group from the tag name if it exists, eg tag_name XMP:Copy1:CreateDate -> Copy1"""
        groups = self.unique_name.split(":")
        if len(groups) == 2:
            return None
        if len(groups) == 3:
            return groups[1]
        raise ValueError(f"This unique name does not contain 2 or 3 groups, as was expected: {self.unique_name}")


def read_metadata(path: str | Path) -> dict[str, list[Tag]]:
    """
    Take path to image directory, return {filename_1: [tag_1, tag_2, ...], filename_2: [tag_1, tag_2, ...], ...}
    """
    tags_with_dash = [f"-{tag}" for tag in TAG_DICTIONARY]

    path = str(path)  # pyexiftool only works with strings or bytes
    with exiftool.ExifToolHelper(common_args = None) as et:
        metadata_list = et.execute_json(*tags_with_dash, "-G0:4", "--ext", "csv", path)  #-G0:4 includes copy names, ex: IPTC:Copy1:DateCreated

    file_dict = {}
    for tag_dict in metadata_list:
        filepath = Path(tag_dict.pop("SourceFile"))  # remove SourceFile tag
        filename = filepath.name
        tag_obj_list = _build_tags(tag_dict)

        file_dict[filename] = tag_obj_list

    return file_dict


def get_datetime(tags: list[Tag]) -> tuple[str, str] | tuple[None, None]:
    """Return "YYYY:MM:DD HH:MM:SS", "offset-type" if datetime is found among tags and in correct format, else None."""
    if not _are_ordered(tags):
        raise ValueError(f"Tag list is not ordered: {tags}")

    for tag in tags:
        typ = tag.type
        if typ == "offset":
            pass

        elif typ == "date":  # will be handled by "time" case
            pass

        elif typ == "datetime":
            datetime_str = tag.value[:19]  # "YYYY:MM:DD HH:MM:SS"
            if _correct_datetime_format(datetime_str): return datetime_str, tag.info["offset"]

        elif typ == "time":
            date_tag = _find_match(tag, tags)
            if date_tag:
                datetime_str = _combine_date_and_time(date_tag, tag)[:19]
                if _correct_datetime_format(datetime_str): return datetime_str, tag.info["offset"]

        else:
            raise ValueError(f"This tag has a messed up type: {repr(tag)}")
    return None, None


def get_offset(tags: list[Tag], datetime_str: str) -> str | None:
    """Return [+-]HH:MM if timezone offset is found in a tag that matches the given datetime_str, else None"""
    if not _are_ordered(tags):
        raise ValueError(f"Tag list is not ordered: {tags}")

    if datetime_str == None:
        return None

    for tag in tags:
        offset_str = _offset_in_str(tag.value)
        if not offset_str:
            continue

        typ = tag.type
        if typ == "offset":
            datetime_tag = _find_match(tag, tags)
            if datetime_tag:
                new_datetime_str = datetime_tag.value[:19]  # "YYYY:MM:DD HH:MM:SS"
                if new_datetime_str == datetime_str:  # timezone will only be accepted if the datetime values match
                    return offset_str

        elif typ == "date":
            pass

        elif typ == "datetime":
            new_datetime_str = tag.value[:19]
            if new_datetime_str == datetime_str:
                return offset_str

        elif typ == "time":
            date_tag = _find_match(tag, tags)
            if date_tag:
                new_datetime_str = _combine_date_and_time(date_tag, tag)[:19]
                if new_datetime_str == datetime_str:
                    return offset_str

        else:
            raise ValueError(f"This tag has a messed up type: {repr(tag)}")
    return None


def _build_tags(tag_dict: dict[str, str]) -> list[Tag]:
    tag_obj_list = []
    for tag_name, value in tag_dict.items():
        tag_obj_list.append(Tag(tag_name, value))
    return tag_obj_list


def _offset_in_str(tag_value: str) -> str | None:
    """
    Return timezone offset as "[+-]HH:MM", eg "+02:00", or None if no offset is found in the string
    """
    pos = tag_value.find("+")
    if pos != -1:
        offset_str = tag_value[pos:]
        if _correct_offset_format(offset_str): return offset_str
        else: pass
    pos = tag_value.find("-")
    if pos != -1:
        offset_str = tag_value[pos:]
        if _correct_offset_format(offset_str): return offset_str
        else: pass
    pos = tag_value.find("Z")
    if pos != -1 and pos == len(tag_value) - 1:
        offset_str = "+00:00"
        return offset_str
    return None


def _are_ordered(tags : list[Tag]) -> bool:
    i = 0
    for tag in tags:
        while i < len(TAG_ORDER) and TAG_ORDER[i] != tag.base_name:
            i += 1
        if i == len(TAG_ORDER):
            return False
    return True


def _combine_date_and_time(tag_1: Tag, tag_2: Tag) -> str:
    if tag_1.type == "date" and tag_2.type == "time":
        return f"{tag_1.value} {tag_2.value}"
    elif tag_1.type == "time" and tag_2.type == "date":
        return f"{tag_2.value} {tag_1.value}"
    else:
        raise ValueError(f"tried to combine something other than a date tag and time tag: {tag_1}, {tag_2}")


def _correct_datetime_format(datetime_str: str | None) -> bool:
    try:
        datetime.datetime.strptime(datetime_str, "%Y:%m:%d %H:%M:%S")
        return True
    except ValueError:
        return False


def _correct_offset_format(offset_str: str) -> bool:
    pattern = re.compile(r"[+-](\d{2}):(\d{2})")
    match = pattern.fullmatch(offset_str)
    if not match:
        return False
    hours, minutes = int(match.groups()[0]), int(match.groups()[1])
    if hours > 14 or minutes > 60:
        return False
    return True


def _find_match(tag: Tag, tag_list: list[Tag]) -> Tag:
    match_name = tag.info["match"]
    duplicate_index = tag.get_duplicate_index()
    if duplicate_index:
        match_name = _insert_duplicate_index(match_name, duplicate_index)

    for tag in tag_list:
        if tag.unique_name == match_name:
            return tag
    return None


def _get_base_name(unique_tag_name: str):
    """return the tag name without the duplicate_index, if it exists. Eg. XMP:Copy1:CreateDate -> XMP:CreateDate"""
    groups = unique_tag_name.split(":")
    if len(groups) == 3:
        name = f"{groups[0]}:{groups[2]}"
    else:
        name = unique_tag_name
    return name


def _insert_duplicate_index(tag_name: str, duplicate_index: str):
    """adds duplicate_index group name to a base tag_name, eg. XMP:CreateDate, Copy1 -> XMP:Copy1:CreateDate"""
    if type(tag_name) != str or type(duplicate_index) != str:
        raise TypeError(f"tag_name: {tag_name}, or duplicate_index: {duplicate_index} were not string")
    groups = tag_name.split(":")
    if not len(groups) == 2:
        raise ValueError("tried to make a unique name of something other than a base name:", tag_name)
    unique_name = f"{groups[0]}:{duplicate_index}:{groups[1]}"
    return unique_name


if __name__ == "__main__":
    path = "/home/johan/programing/image/new/icloud_pictures_3/tests/photos/curated_collection"

    metadata_dict = read_metadata(path)

    tag_list = metadata_dict["IMG_8302.JPG"]


    # for filename, tags in metadata_dict.items():
    #     contains_copy_tag = False
    #     for tag in tags:
    #         if tag.base_name != tag.unique_name:
    #             yep = True
    #             break
    #     if contains_copy_tag:
    #         print(filename)
    #         for tag in tags: print(tag)
    #         print()

    for filename, tags in metadata_dict.items():

        print(filename)
        datetime_str = get_datetime(tags)
        timezone_str = get_offset(tags, datetime_str)
        print(datetime_str)
        print(timezone_str)
        print()

    # offset = get_offset(metadata_dict)
    # print(offset)

