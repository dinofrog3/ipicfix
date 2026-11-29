import argparse
import logging
import os
import shutil
import sys
import unicodedata
from enum import Enum
from pathlib import Path

from exiftool import ExifTool

from ipicfix.read_csv import read_csv_directory
from ipicfix.read_metadata import read_metadata, get_datetime, get_offset
from ipicfix.timestamp import Timestamp, parse_csv_timestamp, parse_metadata_timestamp
from ipicfix.img import Img, Category
from ipicfix.calculate import resolve_canonical_timestamp
from ipicfix.write import write_imgs, copy_imgs, write_csv

logging.basicConfig(level=logging.INFO, format="%(message)s")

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


def enough_space(img_path: Path, output_path: Path) -> bool:
    img_size = sum(f.stat().st_size for f in Path(img_path).rglob('*') if f.is_file())

    target = output_path.resolve()
    while not target.exists() and target != target.parent:
        target = target.parent

    if hasattr(os, "statvfs"):  # Unix: excludes root-reserved blocks
        st = os.statvfs(target)
        available = st.f_bavail * st.f_frsize
    else:  # Windows
        available = shutil.disk_usage(target).free

    headroom = 0.05
    return available >= img_size * (1 + headroom)


def pre_checks(input_path: Path, output_path: Path, dry_run: bool) -> None:
    errors = False
    try:
        with ExifTool() as _:
            pass
    except FileNotFoundError:
        logging.error("exiftool not found on PATH. Install it and make sure 'exiftool -ver' works.")
        errors = True


    if not input_path.exists():
        logging.error(f"Input directory does not exist: '{input_path}'")
        errors = True

    if not dry_run:
        if Path(output_path).exists() and any(Path(output_path).iterdir()):
            logging.error("Output directory already exists and is not empty. Please empty it or provide another path.")
            errors = True

        if not enough_space(img_path=input_path, output_path=output_path):
            logging.error("Not enough space on disk to copy images.")
            errors = True

    if errors:
        sys.exit(1)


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
            category = Category.DUPLICATE_CSV
        elif normalized_name not in csv_dict:
            csv_timestamp = Timestamp(None, None)
            category = Category.MISSING_CSV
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
        if imgs[name].category == Category.MISSING_CSV:
            no_data_imgs[name] = imgs.pop(name)
        elif imgs[name].category == Category.DUPLICATE_CSV:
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


#TODO: make it possible to supply path to exiftool executable
def main(input_path: Path, output_path: Path, fallback: Fallback = Fallback.METADATA, dry_run: bool = False):
    if not output_path:
        output_path = input_path.parent/"IPICFIX_OUTPUT"
    pre_checks(input_path=input_path, output_path=output_path, dry_run=dry_run)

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
        sys.exit(0)

    logging.info("Copying and Updating Metadata of Resolved Photos")
    write_errors = write_imgs(imgs=imgs, input_path=input_path, output_path=output_path)

    logging.info("Copying Remainig Photos")
    copy_imgs(imgs=write_errors, input_path=input_path, output_path=output_path)
    copy_imgs(imgs=missing_csv_imgs, input_path=input_path, output_path=output_path)
    copy_imgs(imgs=duplicate_csv_imgs, input_path=input_path, output_path=output_path)

    write_csv(uncertain_imgs, output_path/"datetime_uncertain.csv")
    write_csv(write_errors, output_path/"exiftool_errors.csv")

    logging.info("\033[32mAll Done  _(˙︶˙」∠)_ \033[0m")


def to_path(value):
    try:
        return Path(value)
    except (TypeError, ValueError) as e:
        raise argparse.ArgumentTypeError(f"{value!r} is not a valid path: {e}")


def bold(text):
    if sys.stdout.isatty():
        return f"\033[1m{text}\033[0m"
    return text


if __name__ == "__main__":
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
    args = parser.parse_args()

    try:
        main(args.input_path, args.output_path, args.fallback, args.dry_run)
    except KeyboardInterrupt:
        logging.error("\nKeyboardInterupt")
        sys.exit(130)

    # Example 1
    # input_path = to_path("tests/csv/contains_duplicates")
    # output_path = to_path("OUTPUT")

    # Example 2
    # input_path = to_path("/home/johan/Downloads/icloud photos/iCloud Photos Part 1 of 8/csv")
    # output_path = to_path("OUTPUT")
    # fallback = Fallback.METADATA
    # dry_run = True

    # try:
    #     main(input_path, output_path, fallback, dry_run)
    # except KeyboardInterrupt:
    #     print("\nUser Interrupted", file = sys.stderr)
    #     sys.exit(130)