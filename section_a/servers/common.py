"""Helpers shared by the three MCP servers: DB access, paths and Aadhaar masking."""
import os
import re
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def db_path():
    return os.environ.get("DATA_DB") or str(HERE / "data" / "kosh.db")


def docs_dir():
    return Path(os.environ.get("DOCS_DIR") or HERE / "data" / "docs")


def connect():
    con = sqlite3.connect(db_path())
    con.row_factory = sqlite3.Row
    return con


def split_csv(s):
    return [x.strip() for x in (s or "").split(",") if x.strip()]


# A 12-digit number written as 4-4-4 (spaces/hyphens) or as 12 digits in a row.
_TWELVE = re.compile(r"(?<!\d)(\d{4})[ -]?(\d{4})[ -]?(\d{4})(?!\d)")
_SPACED = re.compile(r"(?<!\d)\d{4}[ -]\d{4}[ -]\d{4}(?!\d)")
_AADHAAR_WORD = re.compile(r"aadhaa?r|aadhar|\buid\b|आधार", re.I)


def find_and_mask_aadhaar(text):
    """Return (masked_text, unmasked_found).

    Every 12-digit number is masked to XXXX XXXX 1234 so the full number never leaves the
    server.  It counts as an unmasked Aadhaar (rule K07) when it is written 4-4-4 or appears
    within 60 characters after an Aadhaar keyword; a plain 12-digit bank account number far
    from such a word is masked but not flagged.
    """
    found = False
    for m in _TWELVE.finditer(text):
        before = text[max(0, m.start() - 60):m.start()]
        if _SPACED.fullmatch(m.group(0)) or _AADHAAR_WORD.search(before):
            found = True
    masked = _TWELVE.sub(lambda m: f"XXXX XXXX {m.group(3)}", text)
    return masked, found
