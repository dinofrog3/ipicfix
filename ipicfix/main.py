import argparse
import logging
import sys
import unicodedata
from enum import Enum
from pathlib import Path

from ipicfix.checks import pre_check_errors
from ipicfix.read_csv import read_csv_directory
from ipicfix.read_metadata import read_metadata, get_datetime, get_offset
from ipicfix.timestamp import Timestamp, parse_csv_timestamp, parse_metadata_timestamp
from ipicfix.img import Img, Category
from ipicfix.calculate import resolve_canonical_timestamp
from ipicfix.write import write_imgs, copy_imgs, write_csv


class Fallback(Enum):  # for imgs where metadata and CSV timestamps are incompatible:
    METADATA = "metadata"  # will fall back to metadata if complete, otherwise use CSV
    CSV = "csv"  # will fallback to CSV

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            value = value.lower()
            for member in cls:
                if member.value.lower() == value:
                    return member
        return None

    def __str__(self):
        return self.value


class PreCheckError(Exception):
    pass


def build_imgs(csv_dict: dict, csv_duplicates_dict: dict, metadata_dict: dict) -> dict[str, Img]:
    def parse_category(csv_row) -> Category:
        if csv_row["hidden"] == "yes": category = Category.HIDDEN
        elif csv_row["favorite"] == "yes": category = Category.FAVORITE
        else: category = Category.STANDARD
        return category

    img_dict = {}
    for name, tags in metadata_dict.items():

        # parse csv datetime and category
        normalized_name = unicodedata.normalize("NFC", name)
        if normalized_name in csv_duplicates_dict:
            csv_timestamp = Timestamp(None, None)
            category = Category.CSV_DUPLICATE
        elif normalized_name not in csv_dict:
            csv_timestamp = Timestamp(None, None)
            category = Category.CSV_MISSING
        else:
            csv_row = csv_dict[normalized_name]
            csv_timestamp = parse_csv_timestamp(csv_row["originalCreationDate"])
            category = parse_category(csv_row)

        #parse metadata datetime (including offset)
        metadata_datetime_str, metadata_offset_type = get_datetime(tags)
        if (metadata_datetime_str, metadata_offset_type) == (None, None):
            metadata_offset_str = None
        elif metadata_offset_type == "utc":
            metadata_offset_str = "+00:00"
        else:
            metadata_offset_str = get_offset(tags, metadata_datetime_str)
        metadata_timestamp = parse_metadata_timestamp(metadata_datetime_str, metadata_offset_str)

        #create img object
        img_dict[name] = Img(
            filename = name,
            category = category,
            metadata_timestamp = metadata_timestamp,
            csv_timestamp = csv_timestamp,
            metadata_tags = tags,
            csv_row = csv_row
        )

    return img_dict


def pop_missing_csv_and_duplicate_csv_imgs(imgs: dict[str, Img]) -> tuple[dict[str, Img], dict[str, Img]]:
    no_data_imgs = {}
    duplicate_imgs = {}
    for name in list(imgs):
        if imgs[name].category == Category.CSV_MISSING:
            no_data_imgs[name] = imgs.pop(name)
        elif imgs[name].category == Category.CSV_DUPLICATE:
            duplicate_imgs[name] = imgs.pop(name)
    return no_data_imgs, duplicate_imgs


def resolve_timestamps(imgs: dict[str, Img]) -> None:
    """
    populate canonical_timestamp for imgs. if that timestamp cannot confidently be determined, leave it empty or fall back to CSV or Metadata
    """
    for name in list(imgs):
        imgs[name].canonical_timestamp = resolve_canonical_timestamp(imgs[name])


def get_uncertain(imgs: dict[str, Img]) -> dict[str, Img]:
    uncertain_imgs = {}
    for name in list(imgs):
        if not imgs[name].canonical_timestamp:
            uncertain_imgs[name] = imgs[name]
    return uncertain_imgs


def resolve_uncertain(imgs: dict[str, Img], fallback: Fallback):
    for name in list(imgs):
        if fallback == Fallback.CSV:
            imgs[name].canonical_timestamp = imgs[name].csv_timestamp
        elif fallback == Fallback.METADATA:
            if imgs[name].metadata_timestamp.is_complete():
                imgs[name].canonical_timestamp = imgs[name].metadata_timestamp
            else:
                imgs[name].canonical_timestamp = imgs[name].csv_timestamp
        else:
            raise ValueError(f"Fallback: '{fallback}' was somethings weird")


def print_imgs(**kwargs):
    for name, imgs in kwargs.items():
        print(f"====================={name}======================")
        for img in imgs.values():
            print(img)
        print()


def process_photos(input_path: Path, output_path: Path, fallback: Fallback = Fallback.METADATA, dry_run: bool = False):
    if pre_check_errors(input_path=input_path, output_path=output_path, dry_run=dry_run):
        raise PreCheckError

    logging.info("Reading CSV and Metadata")
    csv_dict, csv_duplicates_dict = read_csv_directory(input_path)
    metadata_dict = read_metadata(input_path)

    logging.info("Resolving Photo Timestamps")
    imgs = build_imgs(csv_dict, csv_duplicates_dict, metadata_dict)
    missing_csv_imgs, duplicate_csv_imgs = pop_missing_csv_and_duplicate_csv_imgs(imgs)

    resolve_timestamps(imgs)
    uncertain_imgs = get_uncertain(imgs)
    resolve_uncertain(uncertain_imgs, fallback)
    if dry_run:
        print_imgs(imgs=imgs, missing_csv_imgs=missing_csv_imgs, duplicate_csv_imgs=duplicate_csv_imgs, uncertain_imgs=uncertain_imgs)
        return

    logging.info("Copying and Updating Metadata of Resolved Photos")
    write_errors = write_imgs(imgs=imgs, input_path=input_path, output_path=output_path)

    logging.info("Copying Remainig Photos")
    copy_imgs(imgs=write_errors, input_path=input_path, output_path=output_path)
    copy_imgs(imgs=missing_csv_imgs, input_path=input_path, output_path=output_path)
    copy_imgs(imgs=duplicate_csv_imgs, input_path=input_path, output_path=output_path)

    write_csv(uncertain_imgs, output_path/"datetime_reveiw.csv")
    write_csv(write_errors, output_path/"exiftool_errors.csv")

    logging.info("\033[32mAll Done  _(˙︶˙」∠)_ \033[0m")


def main(argv=None):
    args = parse_args(argv)
    output_path = args.output_path if args.output_path else args.input_path.parent/"IPICFIX_OUTPUT"
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    try:
        process_photos(args.input_path, output_path, args.fallback, args.dry_run)
    except PreCheckError:
        sys.exit(1)
    except KeyboardInterrupt:
        logging.error("\nKeyboardInterupt")
        sys.exit(130)


def parse_args(argv=None):
    def to_path(value):
        try:
            return Path(value)
        except (TypeError, ValueError) as e:
            raise argparse.ArgumentTypeError(f"{value!r} is not a valid path: {e}")

    parser = argparse.ArgumentParser(formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("input_path",
        type=to_path,
        help="path to directory containing photos and .csv files, e.g. '/home/user/Downloads/iCloud Photos Part 3 of 8/Photos'"
    )
    parser.add_argument(
        "-o", "--output_path",
        required=False,
        type=to_path,
        help="chose different output directory. default is input_path/../IPICFIX_OUTPUT",
    )
    parser.add_argument(
        "-f", "--fallback",
        type=Fallback,
        choices=list(Fallback),
        default=Fallback.METADATA,
        help=(
            "determine what value to fall back to when an image contains both CSV datetime and metadata datetime and they are incompatible.\n"
            "- 'metadata' - (default) fall back to metadata if it is complete (both date, time and timezone), otherwise use CSV\n"
            "- 'csv' - always fall back to CSV"
        )
    )
    parser.add_argument(
        "-n", "--dry_run",
        action="store_true",
        help="show the result without making any changes",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()
