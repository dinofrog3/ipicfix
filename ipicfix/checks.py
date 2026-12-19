import logging
import os
import shutil
from pathlib import Path

from exiftool import ExifTool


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


def pre_check_errors(input_path: Path, output_path: Path, dry_run: bool) -> None:
    errors = False
    try:
        with ExifTool() as _:
            pass
    except FileNotFoundError:
        logging.error("exiftool not found on PATH. Install it and make sure 'exiftool -ver' works.")
        errors = True


    if not input_path.exists():
        logging.error(f"Input directory '{input_path}' does not exist.")
        errors = True

    if not dry_run:
        if Path(output_path).exists() and any(Path(output_path).iterdir()):
            logging.error(f"Output directory '{output_path}' already exists and is not empty. Please empty it or provide another path.")
            errors = True

        if not enough_space(img_path=input_path, output_path=output_path):
            logging.error("Not enough space on disk to copy images.")
            errors = True

    return errors
