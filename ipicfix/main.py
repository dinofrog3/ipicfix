import argparse
from pathlib import Path

from ipicfix.read_csv import read_csv_directory
from ipicfix.read_metadata import read_metadata, get_datetime, get_offset
from ipicfix.timestamp import Timestamp, parse_csv_timestamp, parse_metadata_timestamp
from ipicfix.img import Img, Category


# def get_csv_datetime_dict(csv_row) -> Timestamp:
#     datetime_dict = {}
#     for name, value in csv_data.items():
#         datetime_str = value["originalCreationDate"]
#         datetime = parse_csv_datetime(datetime_str)
#         datetime_dict[name] = datetime

#     return datetime_dict

#     csv_datetime_str_dict = { name: value["originalCreationDate"] for name, value in csv_data.items() }
#     csv_datetime = { name: parse_csv_datetime(string) for name, string in csv_datetime_str_dict.items() }
#     print(csv_datetime)


def parse_category(csv_row) -> Category:
    if csv_row["hidden"] == "yes": category = Category.HIDDEN
    elif csv_row["favorite"] == "yes": category = Category.FAVORITE
    else: category = Category.STANDARD
    return category


def build_img_objects(csv_dict, metadata_dict) -> dict[str: Img]:
    img_dict = {}
    for name, tags in metadata_dict.items():
        # parse csv datetime and category
        try:
            csv_row = csv_dict[name]
        except KeyError:
            csv_row = None
        if csv_row:
            csv_timestamp = parse_csv_timestamp(csv_row["originalCreationDate"])
            category = parse_category(csv_row)
        else:
            csv_timestamp = Timestamp(None, None)
            category = Category.NO_DATA

        #parse metadata datetime (including offset)
        metadata_datetime_str = get_datetime(tags)
        metadata_offset = get_offset(tags)
        metadata_timestamp = parse_metadata_timestamp(metadata_datetime_str, metadata_offset)

        #create img object
        img_dict[name] = Img(filename = name, category = category, metadata_timestamp = metadata_timestamp, csv_timestamp = csv_timestamp)

    return img_dict


def main(csv_path: Path, img_path: Path, output_path: Path):
    csv_dict = read_csv_directory(csv_path)
    metadata_dict = read_metadata(img_path)

    imgs = build_img_objects(csv_dict, metadata_dict)

    print("imgs len:", len(imgs))

    # read csv
    # read metadata
        # parse timezone, time and date from metadata
    # create img objects. for each one:
    # if date and time but no timezone, calculate timezone with LOCAL - UTC
        # make sure timezone is in list of all timezones
        # if only local TIME and no local DATE, make sure not in ambiguous offsets: 12, 13, 14, aka: -12, -11, -10
    # if still no timezone, use UTC
    # write timezone and canonical time seconds to img
    # run exiftool and update metadata date and time. output to FAVORITE, HIDDEN, STANDARD or NOT_IN_CSV


def to_path(value):
    try:
        return Path(value)
    except (TypeError, ValueError) as e:
        raise argparse.ArgumentTypeError(f"{value!r} is not a valid path: {e}")


if __name__ == "__main__":

    # Add Later:
    # parser = argparse.ArgumentParser()
    # parser.add_argument("-c", "-csv_path", dest="csv_path", required=True, type=to_path)
    # parser.add_argument("-i", "-img_path", dest="img_path", required=True, type=to_path)
    # parser.add_argument("-o", "-output_path", dest="output_path", required=True, type=to_path)
    # args = parser.parse_args()

    # main(args.csv_path, args.img_path, args.output_path)

    # Example 1
    # csv_path = to_path("tests/csv/four_samples")
    # img_path = to_path("tests/photos/four_samples")
    # output_path = to_path("OUTPUT")

    # Example 2
    csv_path = to_path("/home/johan/Downloads/icloud photos/iCloud Photos Part 2 of 8/csv")
    img_path = to_path("/home/johan/Downloads/icloud photos/iCloud Photos Part 2 of 8/Photos")
    output_path = to_path("OUTPUT")

    main(csv_path, img_path, output_path)