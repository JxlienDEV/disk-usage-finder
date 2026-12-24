"""Find the largest folders and files under a path. Read only."""

import re

UNITS = ["B", "KB", "MB", "GB", "TB"]


def parse_size(text):
    """Turn a size like "100MB" into a number of bytes."""
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?) ?([KMGT]?B)?", text.strip().upper())
    if not match:
        raise ValueError(f"not a valid size: {text!r} (example: 100MB)")
    number, unit = match.groups()
    return int(float(number) * 1024 ** UNITS.index(unit or "B"))


def format_size(size):
    """Turn a number of bytes into a readable size like "1.5 MB"."""
    for unit in UNITS:
        # Compare the rounded value, otherwise 1048575 bytes would show as "1024.0 KB".
        if round(size, 1) < 1024 or unit == UNITS[-1]:
            break
        size /= 1024
    return f"{size} B" if unit == "B" else f"{size:.1f} {unit}"
