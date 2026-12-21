# ipicfix

**Fix capture dates and timezones in your iCloud Photos export.**

ipicfix reconciles the date and time metadata in your photos and videos with the CSV files included in your iCloud Photos export. It preserves precise timing and timezone information wherever possible, giving your media a single trustworthy metadata timestamp, helping it appear with the right date, time and timezone in image viewing software such as [Immich](https://immich.app/), Google Photos, etc.

Corrected copies are organized into `hidden/`, `favorites/`, and `standard/` folders. **Your original files are never modified.**


## Requirements

- Python 3.10 or later
- [Phil Harvey's ExifTool](https://exiftool.org/), installed and available on your `PATH`

To check that ExifTool is available:

```sh
exiftool -ver
```

## Quick Start
1. Download and extract your iCloud Photos export from [privacy.apple.com](https://privacy.apple.com/).
2. Install ipicfix:
```sh
pipx install ipicfix
# or: uv tool install ipicfix
# or: pip install ipicfix
# or clone this repo and run: pip install .
```
If you have issues installing with `pip`, try installing it in a [virtual environment](https://www.geeksforgeeks.org/python/create-virtual-environment-using-venv-python/), or, preferably, switching to [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/stable/) since they handle that stuff for you.

3. Run ipicfix with the path to the export's `Photos` directory. E.g.:
```sh
ipicfix "/home/username/Downloads/iCloud Photos Part 2 of 6/Photos"
```
Repeat step **3** for every iCloud Photos directory.


## Output

By default, ipicfix writes to `IPICFIX_OUTPUT/` in the parent of the input directory, i.e. next to the `Photos` directory.

```text
IPICFIX_OUTPUT/
├── hidden/
├── favorites/
├── standard/
├── csv_missing/
├── csv_duplicate/
├── exiftool_errors.json
└── datetime_review.json
```

Files normally go into `hidden/`, `favorites/`, or `standard/`, with their metadata updated to the determined [canonical capture time](#how-capture-time-is-chosen). You can move them to your preferred storage location after resolving any [potential issues](#potential-issues). For example uploading them to your immich server like this:
```bash
immich upload --album-name "favorites" --recursive "IPICFIX_OUTPUT/favorites"
```
Note that output directories and files are only created when needed. You may for example only end up with a single `standard/` directory containing all your images.

## Potential Issues
Files with processing issues are handled as follows:

| Issue | What happens |
| --- | --- |
| No matching CSV entry | The file is placed in `csv_missing/` without changes to its metadata. |
| Duplicate CSV entries | The file is placed in `csv_duplicate/` without changes to its metadata. |
| ExifTool cannot update the metadata | The file is placed in `hidden/`, `favorites/`, or `standard/` **without changes** to its metadata and listed in `exiftool_errors.json`. |
| The CSV and metadata datetimes cannot be confidently reconciled | The file is updated using the [fallback setting](#options), placed in `hidden/`, `favorites/`, or `standard/`, and listed in `datetime_review.json`. |


### Datetime Review
A file listed in `datetime_review.json` is not really an issue as much as it is a signal that this file's date could have been interpreted in two different ways, i.e. when the time difference between the metadata and csv is larger than 1 second and not a **valid UTC offset** (±1s). This usually happens when a file contains metadata tags that Apple ignored and instead stored the _import time_ to Apple Photos. I have for example observed it in external screenshots where Apple ignored the `PNG:CreationTime` tag, and in some iPhone videos from 2015 and earlier, where Apple's capture time seems to mark the end of the recording rather than the start.

Generally, the metadata seems to be the more reliable source of the two in these conflicts, which is why it is chosen as the standard fallback. However, if you just want your images to appear in the same order as in your Apple library, you can choose to always fall back to the CSV date with `--fallback csv`. Nevertheless, if you want to be absolutely sure that the file's original capture date is correct, you can consult the `datetime_review.json` file and [update the file manually](#manually-update-datetime) if you discover an incorrect canonical datetime.


### CSV Missing, Duplicates and ExifTool Errors
Files placed in `csv_duplicate` or `csv_missing` or listed in `exiftool_errors.json` have only been copied to their respective locations and have not had their metadata updated by ipicfix. You can [review them manually](#manually-update-datetime) to see if the file's metadata datetime is already present and correct, and update it if not. A file listed in `exiftool_errors.json` likely means the file is corrupt. I would recommend downloading that specific file from iCloud, replacing the old one and running ipicfix again. Files with missing and duplicate CSV entries are likely due to a bug in the export. Requesting another export of course takes time, and might have the same issue, so manually updating them is probably quicker. Duplicate CSV files could also be fixed by removing the duplicate CSV entry and running ipicfix again.

That said, `csv_missing`, `csv_duplicate` and `exiftool_errors` should be relatively rare, ~1 in 1000 files. If you encounter them more often, or encounter any other issues, please [open an issue](https://github.com/dinofrog3/ipicfix/issues) or email me at poppe333@hotmail.com with the subject "ipicfix".


## Options

| Flag | Description |
| --- | --- |
| `-o`, `--output PATH` | Write to a different output directory. The default is `<photos_path>/../IPICFIX_OUTPUT/`. |
| `-n`, `--dry-run` | Preview file categories, CSV and metadata datetimes, and the chosen capture times without copying media or updating metadata. |
| `-f`, `--fallback {metadata,csv}` | Choose which datetime to use for uncertain files. The default is `metadata`. |

<br>

With `--fallback metadata`, an uncertain file uses its metadata datetime if it includes a date, time, and timezone; otherwise, it uses the CSV datetime. With `--fallback csv`, uncertain files always use the CSV datetime. Either way, the files are listed in `datetime_review.json` if you want to manually review them.

Examples:

```sh
# Preview the results
ipicfix --dry-run "/path/to/Photos" > results.txt

# Choose an output directory
ipicfix --output "/path/to/output" "/path/to/Photos"

# Prefer CSV datetimes for uncertain files
ipicfix --fallback csv "/path/to/Photos"
```

## How Capture Time is Chosen

Apple's timestamps, written in the CSV files of your Photos export, are stored in GMT (i.e. UTC+0) and do not preserve the original timezone or sub-minute precision. Existing media metadata may contain that information, so ipicfix uses both sources to choose a **canonical datetime**: the capture time written to the output copy.

| Available information | How ipicfix chooses the datetime |
| --- | --- |
| No datetime in the metadata | Use the **CSV datetime**. |
| Metadata datetime without a timezone | Compare it with the CSV datetime. If the difference corresponds to a valid UTC offset, use the **metadata datetime with that offset**. Otherwise, list the file in `datetime_review.json` and use the **CSV datetime**. |
| Metadata datetime with a timezone, consistent with the CSV | Use the **metadata datetime**, retaining its precision and timezone information. |
| Metadata datetime with a timezone, inconsistent with the CSV | List the file in `datetime_review.json` and use the [**configured fallback**](#options). Prioritizes **metadata datetime** by default. |

<br>

**Sub-Second Inaccuracies**<br>
When verifying that the metadata and CSV match and estimating timezones, ipicfix allows a **one-second tolerance** around each minute boundary to account for sub-second timing inaccuracies, which have been observed to occur.

**Estimating Timezone**<br>
Estimating the timezone by taking the difference between the CSV and metadata is essentially extrapolating the timezone apple assumed when importing the file. For example, if you took a screenshot in a timezone with UTC offset +02:00, the metadata might store the local time `14:31:11`, while Apple stores `12:31 GMT`. By taking the difference we can extract this information. The difference is only accepted if it is a valid UTC offset. An accidental match is theoretically possible, but very unlikely and relatively harmless. If it did occur, a file which would otherwise be listed in `datetime_review.json`, would instead be confidently assigned an incorrect timezone, although retain the same absolute time as the CSV.

**Note**<br>
This way of reconciling the metadata with the CSV data is the essential difference between ipicfix and the alternative open source project [icloud-photos-export-fix](https://github.com/zainepils/icloud-photos-export-fix), which ignores the existing metadata and overwrites it with the CSV data.


## Metadata Handling
<details>

A long time went into deciding which metadata tags to read and write in this project. The standards for date/time metadata tags are a mess and there is no tag which universally and unambiguously dates the original capture/creation time of a media file. `EXIF:DateTimeOriginal` (along with `EXIF:OffsetTimeOriginal`) is the gold standard, but is not present in all file types. Immich therefore has to read from and write to a list of metadata tags to ensure images are displayed with the correct datetime across different image viewing software.


### Read
The philosophy behind ipicfix's [read_tags](ipicfix/json/read_tags.json) is to only consider tags that are strictly meant to represent original capture/creation time, and exclude tags which _often_ represent original capture time, but _could_ represent something else (such as the time an analog image was converted to digital). Therefore, tags like `EXIF:CreateDate`, `XMP:DateTimeDigitized` and `IPTC:DigitalCreationTime` are not read. The thought was: since we have the CSV as a secondary data source, incorrect metadata would cause more trouble than missing metadata.


### Write
The [write_tags](ipicfix/json/write_tags.json) are even more strict. Here the thought was to leave the media as close to the original as possible, so as to not accidentally overwrite any additional information, and still leave it with unambiguous original timestamps which would be correctly recognized by most image-viewing software. Such software, like Immich, Google Photos and OneDrive are generally more liberal with which tags they choose to read. However they generally read it in a hierarchy and pick the most trustworthy tag they can find for the media type they are reading. The [write_tags](ipicfix/json/write_tags.json) are chosen to be at the top of those hierarchies and should result in a correctly displayed date in most programs. If you ever find that your images display the wrong date in a certain application, please [open an issue](https://github.com/dinofrog3/ipicfix/issues) or email me at poppe333@hotmail.com with the subject "ipicfix".


### Sub-Second Precision
Sub-second tags like `EXIF:SubSecTimeOriginal` are not read or written to by ipicfix, so their precision is preserved. Tags which by convention are _not supposed_ to store sub-second precise tags, but _technically could_, like `XMP:CreateDate` will however not have their sub-second precision considered and will be overwritten.


### Timezone
Timezone information can be particularly tricky for image viewing software to determine. Immich, for example, might combine the datetime of tag A at the top of its _tag hierarchy_ with the timezone of a completely unrelated tag B at the bottom of its tag hierarchy if A was missing a timezone, potentially shifting the actual capture time by a few hours. To prevent quirks like this, ipicfix always writes an explicit timezone in every [write tag](ipicfix/json/write_tags.json) that supports it. If no UTC offset can be found in the metadata, the program always falls back to the CSV datetime, written in UTC, aka offset +00:00. This way, no potential unrelated tags can mess up the timezone interpretation.


### ExifTool Command
When writing the tags for a file, _all_ write-tags are passed into an ExifTool command, and ExifTool automatically writes the ones which are compatible with that files type, and skips the rest. Below is a table, showing what tag families are supported by different file types.


### Tag Families Supported by File Types:

|      | EXIF | XMP | IPTC | QuickTime | PNG |
| ---- | ---- | --- | ---- | --------- | --- |
| JPEG | ✗    | ✗   | ✗    |           |     |
| HEIC | ✗    | ✗   |      |           |     |
| PNG  | ✗    | ✗   | ✗    |           | ✗   |
| TIFF | ✗    | ✗   | ✗    |           |     |
| JP2  | ✗    | ✗   | ✗    |           |     |
| MOV  |      | ✗   |      | ✗         |     |
| MP4  |      | ✗   |      | ✗         |     |
| M4V  |      | ✗   |      | ✗         |     |
| WEBP | ✗    | ✗   |      |           |     |
| GIF  |      | ✗   |      |           |     |
| DNG  | ✗    | ✗   | ✗    |           |     |
| RAF  | ✗    | ✗   | ✗    |           |     |

✗ = tag family supported by this file type
</details>

## Manually Configure Datetime
If you want to manually alter a file's metadata, which you may for example want to do for the files listed in `datetime_review.json` if you think a canonical datetime is incorrect, you can do so with ExifTool.

### Check Tags:
To see the original capture time tags set for a file, use the following command:
```sh
exiftool -G0:1 -j -EXIF:OffsetTimeOriginal -EXIF:DateTimeOriginal -XMP:DateTimeOriginal -XMP:DateCreated -XMP:CreateDate -IPTC:DateCreated -IPTC:TimeCreated -QuickTime:CreationDate -QuickTime:ContentCreateDate -QuickTime:CreateDate -EXIF:GPSDateStamp -EXIF:GPSTimeStamp -PNG:CreationTime "file.jpg"
```

### Set Tags:
In order to update the metadata tags for a file, first set these variables in a shell:<br>
**Sh, Bash, Zsh (Linux / Mac):**
```sh
DATETIME="YYYY:MM:DD hh:mm:ss+hh:mm"
```
```sh
UTC_DATETIME="YYYY:MM:DD hh:mm:ss"  # time in UTC. It should differ from $DATETIME by the given timezone 
```
```sh
FILE="file.mp4"
```
```sh
OUTPUT="output/"
```
**Powershell (Windows):**
```powershell
$DATETIME="YYYY:MM:DD hh:mm:ss+hh:mm"
```
```powershell
$UTC_DATETIME="YYYY:MM:DD hh:mm:ss"  # time in UTC. It should differ from $DATETIME by the given timezone 
```
```powershell
$FILE="file.mp4"
```
```powershell
$OUTPUT="output/"
```
And then run this ExifTool command:
```sh
exiftool -EXIF:OffsetTimeOriginal="$DATETIME" -EXIF:DateTimeOriginal="$DATETIME" -XMP:DateTimeOriginal="$DATETIME" -XMP:DateCreated="$DATETIME" -XMP:CreateDate="$DATETIME" -IPTC:DateCreated="$DATETIME" -IPTC:TimeCreated="$DATETIME" -QuickTime:CreationDate="$DATETIME" -QuickTime:CreateDate="$UTC_DATETIME" -PNG:CreationTime="$DATETIME" -o "$OUTPUT" "$FILE"
```
You can then confirm that the tags are updated with the [check command](#check-tags) above.


## License

Copyright (C) 2026 Johan Tjörnmark

This is free software, licensed under the GPL-3.0-or-later. You are free to use, modify, and share it, and if you distribute modified versions, you must
do so under the same license. See [LICENSE](LICENSE) for the full terms.