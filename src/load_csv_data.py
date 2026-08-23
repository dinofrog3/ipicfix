import csv
from pathlib import Path
import sys
import time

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

def read_csv_file(file_path: Path) -> dict:
    if not file_path.exists():
        raise FileNotFoundError(f"File does not exist: {file_path}")

    photos = {}

    with open(file_path) as csv_file:
        reader = csv.DictReader(csv_file)

        if set(reader.fieldnames) != set(EXPECTED_COLUMNS):
            raise ValueError(
                f"Expected columns {EXPECTED_COLUMNS.keys()}, "
                f"got {reader.fieldnames}"
            )

        for row in reader:
            filename = row.pop("imgName")
            photos[filename] = row
    
    return photos


def read_csv_directory(directory_path: Path) -> dict:
    if not directory_path.exists():
        raise FileNotFoundError(f"Directory does not exist: {directory_path}")
    
    photos = {}

    exists_csv_in_directory = False
    for file in directory_path.iterdir():
        if file.suffix == ".csv":
            photos.update(read_csv_file(file))
            exists_csv_in_directory = True
    
    if not exists_csv_in_directory:
        raise FileNotFoundError(f"Tried to read CSV-data from directory not containing .csv files: {directory_path}")
    
    return photos

if __name__ == "__main__":
    path = Path(sys.argv[1])

    print(f"Loading CSV data from directory path: {path}")

    start_time = time.time()
    photos = read_csv_directory(path)
    end_time = time.time()

    print(f"Finished loading CSV data in {end_time - start_time:.2f} seconds")

    for key, value in photos.items():
        print(key, value)