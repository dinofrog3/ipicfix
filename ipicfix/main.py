import argparse
import os
import sys
import shutil
from pathlib import Path

from exiftool import ExifTool

from ipicfix.read_csv import read_csv_directory
from ipicfix.read_metadata import read_metadata, get_datetime, get_offset
from ipicfix.timestamp import Timestamp, parse_csv_timestamp, parse_metadata_timestamp
from ipicfix.img import Img, Category
from ipicfix.calculate import calculate_canonical_timestamp
from ipicfix.write import write_imgs, copy_imgs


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


def pre_checks(csv_path: Path, img_path: Path, output_path: Path) -> None:
    errors = False
    try:
        with ExifTool() as _:
            pass
    except FileNotFoundError:
        print("exiftool not found on PATH. Install it and make sure 'exiftool -ver' works.", file = sys.stderr)
        errors = True

    if Path(output_path).exists() and any(Path(output_path).iterdir()):
            print("Output directory already exists and is not empty. Please empty it or provide another path.", file = sys.stderr)
            errors = True

    if not img_path.exists():
        print(f"Photo directory does not exist: '{img_path}'", file = sys.stderr)
        errors = True

    if not csv_path.exists():
        print(f"CSV directory does not exist: '{csv_path}'", file = sys.stderr)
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


def pop_no_data_and_duplicate_imgs(imgs: dict[str, Img]) -> tuple[dict[str, Img], dict[str, Img]]:
    no_data_imgs = {}
    duplicate_imgs = {}
    for name in list(imgs):
        if imgs[name].category == Category.MISSING_CSV:
            no_data_imgs[name] = imgs.pop(name)
        elif imgs[name].category == Category.DUPLICATE_CSV:
            duplicate_imgs[name] = imgs.pop(name)
    return no_data_imgs, duplicate_imgs


def calculate(imgs: dict[str, Img]) -> None:
    for name in list(imgs):
        imgs[name].canonical_timestamp = calculate_canonical_timestamp(imgs[name])


#TODO: make it possible to supply path to exiftool executable
def main(csv_path: Path, img_path: Path, output_path: Path):
    pre_checks(csv_path=csv_path, img_path=img_path, output_path=output_path)

    csv_dict, csv_duplicates_dict = read_csv_directory(csv_path)
    metadata_dict = read_metadata(img_path)

    imgs = build_imgs(csv_dict, csv_duplicates_dict, metadata_dict)
    no_data_imgs, duplicate_imgs = pop_no_data_and_duplicate_imgs(imgs)

    calculate(imgs)

    write_imgs(imgs=imgs, input_path=img_path, output_path=output_path)
    copy_imgs(imgs=no_data_imgs, input_path=img_path, output_path=output_path)
    copy_imgs(imgs=duplicate_imgs, input_path=img_path, output_path=output_path)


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
    # csv_path = to_path("tests/csv/contains_duplicates")
    # img_path = to_path("tests/photos/four_samples")
    # output_path = to_path("OUTPUT")

    # Example 2
    csv_path = to_path("/home/johan/Downloads/icloud photos/iCloud Photos Part 2 of 8/csv")
    img_path = to_path("/home/johan/Downloads/icloud photos/iCloud Photos Part 2 of 8/Photos")
    output_path = to_path("OUTPUT")

    try:
        main(csv_path, img_path, output_path)
    except KeyboardInterrupt:
        print("\nUser Interrupted", file = sys.stderr)
        sys.exit(130)