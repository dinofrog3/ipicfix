from pathlib import Path
from enum import Enum
from dataclasses import dataclass
from ipicfix.timestamp import Timestamp

class Category(Enum):
    HIDDEN = "hidden"
    FAVORITE = "favorites"
    STANDARD = "standard"
    CSV_MISSING = "csv_missing"
    CSV_DUPLICATE = "csv_duplicate"

@dataclass
class Img():
    filename: str
    category: Category
    metadata_timestamp: Timestamp
    csv_timestamp: Timestamp
    metadata_tags: list
    csv_row: dict

    # Filled in Later
    canonical_timestamp: None | Timestamp

    def __init__(self, filename: str, category: Category, metadata_timestamp: Timestamp, csv_timestamp: Timestamp, metadata_tags: list, csv_row: dict):
        self.filename = filename
        self.category = category
        self.metadata_timestamp = metadata_timestamp
        self.csv_timestamp = csv_timestamp
        self.metadata_tags = metadata_tags
        self.csv_row = csv_row

        self.canonical_timestamp = None

    def __str__(self):
        return f"{self.filename}: {self.category.name}, metadata: {self.metadata_timestamp}, csv: {self.csv_timestamp}, canonical: {self.canonical_timestamp}"