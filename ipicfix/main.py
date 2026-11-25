import argparse
import os
import shutil
import sys
from enum import Enum
from pathlib import Path

from exiftool import ExifTool

from ipicfix.read_csv import read_csv_directory
from ipicfix.read_metadata import read_metadata, get_datetime, get_offset
from ipicfix.timestamp import Timestamp, parse_csv_timestamp, parse_metadata_timestamp
from ipicfix.img import Img, Category
from ipicfix.calculate import resolve_canonical_timestamp
from ipicfix.write import write_imgs, copy_imgs


class Fallback(Enum):
    MANUAL = "manual"  # will always leave uncertain images for manual evaluation
    AUTOMATIC = "automatic"  # will fall back to metadata if complete, otherwise use CSV
    METADATA = "metadata"  # will fall back to metadata if complete, otherwise will use Manual
    CSV = "csv"  # will fallback to CSV values for uncertain image dates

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


def pre_checks(csv_path: Path, img_path: Path, output_path: Path, dry_run: bool) -> None:
    errors = False
    try:
        with ExifTool() as _:
            pass
    except FileNotFoundError:
        print("exiftool not found on PATH. Install it and make sure 'exiftool -ver' works.", file = sys.stderr)
        errors = True

    if not img_path.exists():
        print(f"Photo directory does not exist: '{img_path}'", file = sys.stderr)
        errors = True

    if not csv_path.exists():
        print(f"CSV directory does not exist: '{csv_path}'", file = sys.stderr)
        errors = True

    if not dry_run:
        if Path(output_path).exists() and any(Path(output_path).iterdir()):
            print("Output directory already exists and is not empty. Please empty it or provide another path.", file = sys.stderr)
            errors = True

        if not enough_space(img_path = img_path, output_path = output_path):
            print("Not enough space on disk to copy images.", file = sys.stderr)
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
        if name in csv_duplicates_dict:
            csv_timestamp = Timestamp(None, None)
            category = Category.DUPLICATE_CSV
        elif name not in csv_dict:
            csv_timestamp = Timestamp(None, None)
            category = Category.MISSING_CSV
        else:
            csv_row = csv_dict[name]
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


def resolve_timestamps(imgs: dict[str, Img], fallback: Fallback) -> None:
    """
    populate canonical_timestamp for imgs. if that timestamp cannot confidently be determined, leave it empty or fall back to CSV or Metadata
    """
    for name in list(imgs):
        calculated_canonical_timestamp = resolve_canonical_timestamp(imgs[name])
        if calculated_canonical_timestamp:
            imgs[name].canonical_timestamp = calculated_canonical_timestamp
            continue
        # reamaining imgs are uncertain
        if fallback == Fallback.CSV:
            imgs[name].canonical_timestamp = imgs[name].csv_timestamp
        elif fallback == Fallback.METADATA:
            if imgs[name].metadata_timestamp.is_complete():
                imgs[name].canonical_timestamp = imgs[name].metadata_timestamp
        elif fallback == Fallback.AUTOMATIC:
            if imgs[name].metadata_timestamp.is_complete():
                imgs[name].canonical_timestamp = imgs[name].metadata_timestamp
            else:
                imgs[name].canonical_timestamp = imgs[name].csv_timestamp
        elif fallback == Fallback.MANUAL:
            pass
        else:
            raise ValueError(f"Fallback: '{fallback}' was somethings weird")


def pop_uncertain_imgs(imgs: dict[str, Img]) -> dict[str, Img]:
    """remove all imgs without canonical timestamp"""
    uncertain_imgs = {}
    for name in list(imgs):
        if not imgs[name].canonical_timestamp:
            uncertain_imgs[name] = imgs.pop(name)
    return uncertain_imgs


def print_imgs(**kwargs):
    for name, imgs in kwargs.items():
        print(f"====================={name}======================")
        for img in imgs.values():
            print(img)
        print()


#TODO: make it possible to supply path to exiftool executable
def main(csv_path: Path, img_path: Path, output_path: Path, fallback: Fallback = Fallback.MANUAL, dry_run: bool = False):
    pre_checks(csv_path=csv_path, img_path=img_path, output_path=output_path, dry_run=dry_run)

    csv_dict, csv_duplicates_dict = read_csv_directory(csv_path)
    metadata_dict = read_metadata(img_path)

    imgs = build_imgs(csv_dict, csv_duplicates_dict, metadata_dict)
    missing_csv_imgs, duplicate_csv_imgs = pop_missing_csv_and_duplicate_csv_imgs(imgs)

    resolve_timestamps(imgs, fallback)
    uncertain_imgs = pop_uncertain_imgs(imgs)

    if dry_run:
        print_imgs(imgs=imgs, missing_csv_imgs=missing_csv_imgs, duplicate_csv_imgs=duplicate_csv_imgs, uncertain_imgs=uncertain_imgs)
        sys.exit(0)

    write_errors = write_imgs(imgs=imgs, input_path=img_path, output_path=output_path)
    copy_imgs(imgs=missing_csv_imgs, input_path=img_path, output_path=output_path)
    copy_imgs(imgs=duplicate_csv_imgs, input_path=img_path, output_path=output_path)
    copy_imgs(imgs=uncertain_imgs, input_path=img_path, output_path=output_path/"manual")
    copy_imgs(imgs=write_errors, input_path=img_path, output_path=output_path/"exiftool_errors")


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
    parser.add_argument(
        "-c", "--csv_path",
        dest="csv_path",
        required=True,
        type=to_path,
        help="path to directory containing csv files"
    )
    parser.add_argument(
        "-i", "--img_path",
        dest="img_path",
        required=True,
        type=to_path,
        help="path to directory containing images",
    )
    parser.add_argument(
        "-o", "--output_path",
        dest="output_path",
        required=True,
        type=to_path,
        help="path to output directory",
    )
    parser.add_argument(
        "-f", "--fallback",
        dest="fallback",
        type=Fallback,
        choices=list(Fallback),
        default=Fallback.MANUAL,
        help=(
            "determine what value to fall back to when an image contains both csv datetime and metadata datetime and they differ.\n"
            f"{bold("note")} that this will {bold("not")} affect images with missing or duplicate CSV entries, which will always simply be copied to:\n"
            "OUTPUT_PATH/missing_csv and OUTPUT_PATH/duplicate_csv, for manual evaluation\n"
            "options:\n"
            "- 'manual' (default) - copy uncertain images to OUTPUT_PATH/manual so you can manually alter them with exiftool\n"
            "- 'automatic' (recommended if you want minimal manual evaluation) - fall back to metadata if it is complete \n"
            "(i.e. contains both datetime and timezone), otherwise use CSV\n"
            "- 'metadata' - (middle ground between manual and automatic) fall back to metadata if it is complete, otherwise use manual\n"
            "- 'csv' - always fall back to CSV"
        )
    )
    parser.add_argument(
        "-n", "--dry_run",
        dest="dry_run",
        action="store_true",
        help="show the result without making any changes",
    )
    args = parser.parse_args()

    try:
        main(args.csv_path, args.img_path, args.output_path, args.fallback, args.dry_run)
    except KeyboardInterrupt:
        print("\nUser Interrupted", file = sys.stderr)
        sys.exit(130)

    # Example 1
    # csv_path = to_path("tests/csv/contains_duplicates")
    # img_path = to_path("tests/photos/four_samples")
    # output_path = to_path("OUTPUT")

    # Example 2
    # csv_path = to_path("/home/johan/Downloads/icloud photos/iCloud Photos Part 1 of 8/csv")
    # img_path = to_path("/home/johan/Downloads/icloud photos/iCloud Photos Part 1 of 8/Photos")
    # output_path = to_path("OUTPUT")
    # fallback = Fallback.METADATA
    # dry_run = True

    # try:
    #     main(csv_path, img_path, output_path, fallback, dry_run)
    # except KeyboardInterrupt:
    #     print("\nUser Interrupted", file = sys.stderr)
    #     sys.exit(130)