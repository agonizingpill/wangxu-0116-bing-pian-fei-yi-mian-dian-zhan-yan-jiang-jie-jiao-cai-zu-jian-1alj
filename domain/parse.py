"""Validate the bench's physical keys, bounded fields, and UTC event stamps."""
from datetime import date, datetime, timezone
import re

from runtime.errors import BusinessError


def code(value, label):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Z][A-Z0-9-]{2,39}",value):
        raise BusinessError(f"{label} requires an uppercase workshop identifier",400)
    return value


def text(value,label,limit=140):
    if not isinstance(value,str) or not value.strip() or len(value.strip())>limit:
        raise BusinessError(f"Invalid {label}",400)
    return " ".join(value.split())


def integer(value,label,low,high):
    if type(value) is not int or not low <= value <= high:
        raise BusinessError(f"Invalid {label} range",400)
    return value


def day(value):
    try:
        parsed=date.fromisoformat(value)
    except (TypeError,ValueError) as error:
        raise BusinessError("Expected a calendar date",400) from error
    if parsed.isoformat()!=value:
        raise BusinessError("Calendar date must be YYYY-MM-DD",400)
    return value


def stamp(value):
    try:
        if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",value):
            raise ValueError
        return datetime.fromisoformat(value).astimezone(timezone.utc)
    except ValueError as error:
        raise BusinessError("Timestamps require seconds and UTC Z suffix",400) from error


def lookup(cursor,label):
    found=cursor.fetchone()
    if found is None:
        raise BusinessError(f"Unknown {label}",404)
    return found
