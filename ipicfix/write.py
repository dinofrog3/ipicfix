import csv
import datetime as dt
import json
import shutil
from importlib import resources
from pathlib import Path

import exiftool
from tqdm import tqdm

from ipicfix.img import Img, Category
from ipicfix.timestamp import Timestamp
from ipicfix.calculate import resolve_canonical_timestamp


with resources.files("ipicfix.json").joinpath("write_tags.json").open() as file:
    TAG_DICTIONARY = json.load(file)


def write_imgs(imgs: dict[str, Img], input_path: str | Path, output_path: str | Path) -> dict[str, Img]:
    """
    Take a dict of Imgs located in input_path, update their metadata based on their canonical_datetime and place the resulting file in output_path/img.Category/
    return a dict of images which encountered an error when copied and written to by exiftool

    Args:
        imgs (dict[str, Img]): dict of imgs to be updated
        input_path (str): parent directory of the imgs
        output_path (str): path to output directory

    Returns:
        None

    Raises:
        ValueError if any img's canonical_timestamp is None or incomplete
        ValueError if output_path already exists and is not empty
    """
    if Path(output_path).exists() and any(Path(output_path).iterdir()):
        raise ValueError("Output dir already exists and is not empty. Please empty it or provide another path.")
    et = exiftool.ExifToolHelper()
    et.run()

    err_dict = {}
    for name, img in tqdm(imgs.items()):
        try:
            _write(et=et, img=img, input_path=str(input_path), output_path=str(output_path))
        except exiftool.exceptions.ExifToolExecuteError as e:
            err_dict[name] = img
    et.terminate()
    return err_dict


def copy_imgs(imgs: dict[str, Img], input_path: str | Path, output_path: str | Path):
    """
    Copy imgs from input_path to output_path / img.category.value
    """
    for img_name in imgs:
        full_input_path = Path(input_path) / img_name
        full_output_path = Path(output_path) / imgs[img_name].category.value
        Path(full_output_path).mkdir(parents=True, exist_ok=True)
        shutil.copy2(full_input_path, full_output_path / img_name)


def write_csv(imgs: dict[str, Img], output_file_path: str | Path) -> None:
    if not imgs:
        return

    parent = Path(output_file_path).parent
    parent.mkdir(exist_ok=True, parents=True)
    header = ["filename", "category", "metadata_datetime", "csv_datetime", "canonical_datetime"]
    rows = [[img.filename, img.category.name, img.metadata_timestamp, img.csv_timestamp, img.canonical_timestamp] for img in imgs.values()]
    with open(output_file_path, "w") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def _write(et: exiftool.ExifToolHelper, img: Img, input_path: str, output_path: str) -> None:
    """
    Take an Img located in input_path, update its datetime metadata tags using a running ExifTool object, based on img.canonical_datetime,
    and place the result in output_path/img.Category/

    Args:
        et (ExifTool): Running ExifTool object
        img (Img): Img object with canonical_datetime and category set
        input_path (str): parent directory of the img
        output_path (str): path to output directory

    Returns:
        None

    Raises:
        exiftool.exceptions.ExifToolExecuteError if exiftool returned a non-zero exit code when writing
        exiftool.exceptions.ExifToolNotRunning error if exiftool is not running
        ValueError if img.canonical_timestamp is None or incomplete
    """
    if not img.canonical_timestamp or not img.canonical_timestamp.is_complete():
        raise ValueError(f"canonical_timestamp not set for img: {img}")
    full_input_path = f"{input_path}/{img.filename}"
    full_output_path = f"{output_path}/{img.category.value}/"
    write_tags = _get_write_tags(img.canonical_timestamp)

    et.execute(*write_tags, "-o", full_output_path, full_input_path)


def _get_write_tags(timestamp: Timestamp) -> list[str]:
    datetime = timestamp.datetime_str()
    tz = timestamp.timezone_str()
    utc_datetime = timestamp.utc_datetime_str()

    write_tags = []
    for tag, template in TAG_DICTIONARY.items():
        value = template.format(datetime=datetime, timezone=tz, utc_datetime=utc_datetime)
        write_tags.append(f"{tag}={value}")
    return write_tags

















if __name__ == "__main__":
    filename = "cm-chat-media-video-1:7310bf05-87f2-5ae4-b961-b773b2bea7b6:2255:0:0.mov"
    input_path = f"/home/johan/programing/image/playground/{filename}"
    output_path = "/home/johan/programing/image/new/icloud_pictures_3/error_photos/OUTPUT"

    img = Img(
            filename=filename,
            category=Category.STANDARD,
            metadata_timestamp=Timestamp(datetime=dt.datetime(2022, 5, 3, 20, 13, 27)),
            csv_timestamp=Timestamp(datetime=dt.datetime(2022, 5, 3, 18, 13, 0), timezone=dt.timezone.utc),
            metadata_tags=None,
            csv_row=None
        )
    img.canonical_timestamp = resolve_canonical_timestamp(img)
    print(img)
    imgs = {filename: img}
    errs = write_imgs(imgs, input_path, output_path)
    print(errs)