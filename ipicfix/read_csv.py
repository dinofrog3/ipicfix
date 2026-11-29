import csv
import unicodedata
from pathlib import Path


EXPECTED_COLUMNS = {
    "imgName": str,
    "fileChecksum": str,
    "favorite": bool,
    "hidden": bool,
    "deleted": bool,
    "originalCreationDate": "datetime",
    "viewCount": int,
    "importDate": "datetime",
}


def read_csv_directory(directory_path: Path) -> tuple[dict[str, dict], dict[str, list[dict]]]:
    if not directory_path.exists():
        raise FileNotFoundError(f"Directory does not exist: {directory_path}")

    unique_photos = {}
    duplicate_photos = {}

    directory_contains_csv = False
    for file in directory_path.iterdir():
        if file.suffix == ".csv" or file.suffix == ".CSV":
            directory_contains_csv = True
            _read_csv_file(file, unique_photos, duplicate_photos)

    if not directory_contains_csv:
        raise FileNotFoundError(f"Tried to read CSV-data from directory not containing .csv files: {directory_path}")

    return unique_photos, duplicate_photos


def _read_csv_file(file_path: Path, unique_photos: dict[str, str], duplicate_photos: dict[str, list[str]]) -> None:
    if not file_path.exists():
        raise FileNotFoundError(f"File does not exist: {file_path}")

    with open(file_path) as csv_file:
        reader = csv.DictReader(csv_file)

        if set(reader.fieldnames) != set(EXPECTED_COLUMNS):
            raise ValueError(
                f"Expected columns {EXPECTED_COLUMNS.keys()}, "
                f"got {reader.fieldnames}"
            )

        for row in reader:
            filename = row.pop("imgName")
            filename = unicodedata.normalize("NFC", filename)
            if filename in unique_photos:
                duplicate_photos[filename] = [unique_photos.pop(filename)]
                duplicate_photos[filename].append(row)
            elif filename in duplicate_photos:
                duplicate_photos[filename].append(row)
            else:
                unique_photos[filename] = row


if __name__ == "__main__":
    import sys
    path = Path(sys.argv[1])

    print(f"Loading CSV data from directory path: {path}")
    photos, duplicates = read_csv_directory(path)

    print("============Photos:==============")
    for key, value in photos.items():
        print(key, value)

    print("===========Duplicates:==================")
    for key, value in duplicates.items():
        print(key)
        for row in value:
            print(row)
