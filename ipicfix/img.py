from pathlib import Path
from enum import Enum
from dataclasses import dataclass
from ipicfix.timestamp import Timestamp

class Category(Enum):
    HIDDEN = "hidden"
    FAVORITE = "favorite"
    STANDARD = "standard"
    NO_DATA = "no_data"

@dataclass
class Img():
    filename: str
    category: Category
    csv_datetime: Timestamp | None
    metadata_datetime: Timestamp

    # Filled in Later
    canonical_datetime: None | Timestamp

    def __init__(self, filename: str, category: Category, csv_datetime: Timestamp | None, metadata_datetime: Timestamp):
        self.filename = filename
        self.category = category
        self.csv_datetime = csv_datetime
        self.metadata_datetime = metadata_datetime

        self.canonical_datetime = None

    def __str__(self):
        return f"{self.filename}: {self.category.name}, metadata: {self.metadata_datetime}, csv: {self.csv_datetime}, canonical: {self.canonical_datetime}"