"""Secure CSV ingestion.

Responsibilities
----------------
* enforce the extension / size / row-count limits;
* decode the file with a documented list of encodings;
* sniff the delimiter instead of assuming a comma;
* read every column as **text** so identifiers keep leading zeros and no
  floating-point conversion happens before the money parser sees the value;
* raise :class:`CSVLoadError` carrying a user-facing message (never a traceback)
  for anything unusable.

Uploaded files are treated as opaque text.  Nothing is executed, evaluated or
imported.
"""

from __future__ import annotations

import csv
import io
import os
from dataclasses import dataclass, field
from typing import BinaryIO, Dict, List, Optional, Union

import pandas as pd

#: Hard limits enforced before parsing.
MAX_FILE_BYTES = 5 * 1024 * 1024          # 5 MB
MAX_ROWS = 20_000                          # per file
ALLOWED_EXTENSIONS = {".csv"}

_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
_DELIMITERS = (",", ";", "\t", "|")


class CSVLoadError(Exception):
    """Raised when an uploaded file cannot be used; the message is user-facing."""

    def __init__(self, message: str, details: Optional[List[str]] = None):
        super().__init__(message)
        self.message = message
        self.details = details or []


@dataclass
class LoadedCSV:
    """A parsed file plus the metadata shown in the upload/preview screens."""

    frame: pd.DataFrame
    columns: List[str]
    row_count: int
    encoding: str
    delimiter: str
    warnings: List[str] = field(default_factory=list)

    @property
    def preview(self) -> List[Dict[str, str]]:
        """First ten rows as plain strings (safe to render in a template)."""
        head = self.frame.head(10)
        rows: List[Dict[str, str]] = []
        for _, row in head.iterrows():
            rows.append({col: ("" if row[col] is None else str(row[col])) for col in self.columns})
        return rows


def _decode(raw: bytes) -> tuple[str, str]:
    """Decode bytes with the first encoding that succeeds, else fall back."""
    for encoding in _ENCODINGS:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    # latin-1 never fails, but keep the branch explicit for clarity.
    return raw.decode("latin-1", errors="replace"), "latin-1"


def _sniff_delimiter(text: str) -> str:
    """Detect the separator from the header line, defaulting to a comma."""
    sample = text[:8192]
    try:
        return csv.Sniffer().sniff(sample, delimiters="".join(_DELIMITERS)).delimiter
    except Exception:
        header = sample.splitlines()[0] if sample.splitlines() else ""
        best, best_count = ",", 0
        for delimiter in _DELIMITERS:
            count = header.count(delimiter)
            if count > best_count:
                best, best_count = delimiter, count
        return best


def _read_bytes(source: Union[str, bytes, BinaryIO]) -> bytes:
    """Normalise the three supported input shapes into bytes."""
    if isinstance(source, bytes):
        return source
    if isinstance(source, (str, os.PathLike)):
        with open(source, "rb") as handle:
            return handle.read()
    if hasattr(source, "read"):
        data = source.read()
        if isinstance(data, str):          # very small test doubles
            data = data.encode("utf-8")
        return data
    raise CSVLoadError("The uploaded file could not be read.")


def validate_upload_name(filename: str) -> str:
    """Check the extension of an uploaded filename and return the suffix."""
    if not filename:
        raise CSVLoadError("No file was selected. Please choose a CSV file.")
    stripped = filename.strip()
    if "." not in stripped:
        raise CSVLoadError("The file has no extension. Please upload a .csv file.")
    suffix = "." + stripped.rsplit(".", 1)[1].lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise CSVLoadError(
            f"'{suffix}' files are not supported. Please upload a comma-separated .csv file."
        )
    return suffix


def load_csv(
    source: Union[str, bytes, BinaryIO],
    *,
    label: str = "file",
    max_bytes: int = MAX_FILE_BYTES,
    max_rows: int = MAX_ROWS,
) -> LoadedCSV:
    """Parse ``source`` into a :class:`LoadedCSV` or raise :class:`CSVLoadError`."""
    raw = _read_bytes(source)

    if not raw or not raw.strip():
        raise CSVLoadError(f"The {label} is empty. Please upload a CSV file containing data.")
    if len(raw) > max_bytes:
        raise CSVLoadError(
            f"The {label} is {len(raw) / (1024 * 1024):.1f} MB, which exceeds the "
            f"{max_bytes / (1024 * 1024):.0f} MB limit."
        )

    text, encoding = _decode(raw)
    delimiter = _sniff_delimiter(text)

    if not text.strip():
        raise CSVLoadError(f"The {label} contains no readable text.")

    # --- header validation on the raw text -------------------------------
    # pandas silently renames duplicate headers ("Amount.1"), so the raw header
    # line is inspected directly; a duplicate name is ambiguous for mapping and
    # is therefore rejected.
    first_line = next((line for line in text.splitlines() if line.strip()), "")
    try:
        raw_header = [cell.strip() for cell in next(csv.reader([first_line], delimiter=delimiter))]
    except (StopIteration, csv.Error):
        raw_header = []
    header_duplicates = {c for c in raw_header if c and raw_header.count(c) > 1}
    if header_duplicates:
        raise CSVLoadError(
            "The file header contains duplicate column names: "
            + ", ".join(sorted(header_duplicates)),
            ["Rename the duplicate columns in the CSV and upload it again."],
        )
    if len([c for c in raw_header if c]) < 2:
        raise CSVLoadError(
            f"The {label} contains only one column. A reconciliation file needs at least "
            "an identifier column and an amount column."
        )

    try:
        frame = pd.read_csv(
            io.StringIO(text),
            sep=delimiter,
            dtype=str,               # never let pandas coerce IDs or amounts
            keep_default_na=False,   # blank cell stays "" instead of NaN
            skip_blank_lines=True,
            engine="python",         # tolerant of ragged rows; we validate below
        )
    except pd.errors.EmptyDataError:
        raise CSVLoadError(f"The {label} has no columns. Please check the file header row.")
    except Exception as exc:  # pandas raises several unrelated parser errors
        raise CSVLoadError(
            f"The {label} could not be parsed as CSV: {exc}",
            ["Check that the file is comma separated and that every row has the same number of fields."],
        )

    warnings: List[str] = []

    # --- header hygiene ---------------------------------------------------
    columns = [str(c).strip() for c in frame.columns]
    if any(col == "" or col.lower().startswith("unnamed:") for col in columns):
        warnings.append(
            "One or more columns have no header name. They cannot be mapped and will be ignored."
        )
    frame.columns = columns

    # Drop completely empty rows but tell the user how many were dropped.
    before = len(frame)
    frame = frame.dropna(how="all")
    frame = frame[~(frame.apply(lambda r: all(str(v).strip() == "" for v in r), axis=1))]
    dropped_blank = before - len(frame)
    # Blank lines are removed by pandas before the frame is built, so they are
    # counted from the raw text instead of from the data frame.
    all_lines = text.splitlines()
    ignored_blank_lines = max(len(all_lines) - 1 - before - dropped_blank, 0)
    if dropped_blank or ignored_blank_lines:
        warnings.append(
            f"{dropped_blank + ignored_blank_lines} completely blank row(s) were ignored."
        )

    if frame.empty:
        raise CSVLoadError(f"The {label} has a header row but no data rows.")

    if len(frame) > max_rows:
        raise CSVLoadError(
            f"The {label} has {len(frame):,} rows which exceeds the {max_rows:,} row limit."
        )

    frame = frame.reset_index(drop=True)
    return LoadedCSV(
        frame=frame,
        columns=columns,
        row_count=len(frame),
        encoding=encoding,
        delimiter=delimiter,
        warnings=warnings,
    )
