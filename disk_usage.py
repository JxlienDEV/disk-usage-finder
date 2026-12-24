"""Find the largest folders and files under a path. Read only."""

import argparse
import heapq
import json
import os
import re
import stat
import sys

UNITS = ["B", "KB", "MB", "GB", "TB"]

# Windows marks a junction with this number. Python 3.11 has no is_junction() yet.
JUNCTION_TAG = 0xA0000003

BAR_WIDTH = 20


def parse_size(text):
    """Turn a size like "100MB" into a number of bytes."""
    # At most 15 digits, because float() turns extremely long numbers into infinity.
    match = re.fullmatch(r"([0-9]{1,15}(?:\.[0-9]+)?) ?([KMGT]?B)?", text.strip().upper())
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


def long_path(path):
    """Return the absolute path in a form that Windows accepts beyond 260 characters."""
    path = os.path.abspath(path)
    if os.name != "nt" or path.startswith("\\\\?\\"):
        return path
    if path.startswith("\\\\"):  # network share: \\server\share
        return "\\\\?\\UNC\\" + path[2:]
    return "\\\\?\\" + path


def is_real_folder(info):
    """Return True for a folder that is neither a symlink nor a junction."""
    # A symlink has its own file type, but a junction looks like a normal folder.
    # Only Windows has reparse tags, so other systems use 0.
    tag = getattr(info, "st_reparse_tag", 0)
    return stat.S_ISDIR(info.st_mode) and tag != JUNCTION_TAG


def scan(path, top=10, min_size=0):
    """Add up all file sizes under path and return the largest folders and files."""
    root = long_path(path)
    folder_sizes = {}  # direct subfolder -> size of everything below it
    largest_files = []  # heap with at most `top` entries, the smallest one first
    total_size = file_count = skipped_folders = skipped_files = 0

    # A list of open folders instead of recursion, so that very deep folders
    # cannot reach Python's recursion limit.
    # Each entry holds the direct subfolder of root that it belongs to.
    pending = [(root, None)]
    while pending:
        folder, subfolder = pending.pop()
        try:
            with os.scandir(folder) as iterator:
                entries = list(iterator)
        except OSError:
            skipped_folders += 1
            continue

        for entry in entries:
            try:
                # On Windows this uses the data of the folder listing. That is fast, but
                # the size can be out of date for open files and hard links.
                info = entry.stat(follow_symlinks=False)
            except OSError:
                skipped_files += 1
                continue

            if is_real_folder(info):
                # Directly under root there is no subfolder yet, so a new one starts here.
                name = subfolder or entry.name
                folder_sizes.setdefault(name, 0)
                pending.append((entry.path, name))
            elif stat.S_ISREG(info.st_mode):
                total_size += info.st_size
                file_count += 1
                if subfolder:
                    folder_sizes[subfolder] += info.st_size
                if info.st_size >= min_size:
                    # Keep only the largest files, so memory use stays small.
                    heapq.heappush(largest_files, (info.st_size, entry.path))
                    if len(largest_files) > top:
                        heapq.heappop(largest_files)

    folders = [(size, name) for name, size in folder_sizes.items() if size >= min_size]
    return {
        "total_size": total_size,
        "file_count": file_count,
        "skipped_folders": skipped_folders,
        "skipped_files": skipped_files,
        "folders": [
            {"name": name, "size": size}
            for size, name in sorted(folders, reverse=True)[:top]
        ],
        "files": [
            {"name": os.path.relpath(file, root), "size": size}
            for size, file in sorted(largest_files, reverse=True)
        ],
    }


def printable(name):
    """Escape line breaks and other control characters in a file name."""
    return "".join(
        char if char.isprintable() else char.encode("unicode_escape").decode()
        for char in name
    )


def format_table(entries):
    """Return one line per entry: size, bar and name. The largest entry has a full bar."""
    if not entries:
        return "  (none)"
    largest = entries[0]["size"] or 1  # avoids a division by zero for empty files
    lines = []
    for entry in entries:
        bar = "#" * round(entry["size"] / largest * BAR_WIDTH)
        size = format_size(entry["size"])
        lines.append(f"  {size:>9}  {bar:<{BAR_WIDTH}}  {printable(entry['name'])}")
    return "\n".join(lines)


def format_report(result):
    """Turn the result of scan into the text for the console."""
    lines = [
        f"Total: {format_size(result['total_size'])} in {result['file_count']} files",
        "",
        "Largest folders",
        format_table(result["folders"]),
        "",
        "Largest files",
        format_table(result["files"]),
    ]
    if result["skipped_folders"] or result["skipped_files"]:
        lines += [
            "",
            f"Skipped because they could not be read: "
            f"{result['skipped_folders']} folders, {result['skipped_files']} files",
        ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Find the largest folders and files under a path. Read only."
    )
    parser.add_argument("path", metavar="PATH", help="folder to look at")
    parser.add_argument(
        "--top", type=int, default=10, help="number of entries per list (default: 10)"
    )
    parser.add_argument(
        "--min-size", default="0", help="hide smaller entries, for example 100MB"
    )
    parser.add_argument("--json", action="store_true", help="print JSON, sizes in bytes")
    args = parser.parse_args()

    # parser.error prints the message and ends the program with exit code 2.
    if args.top < 1:
        parser.error("--top must be at least 1")
    try:
        min_size = parse_size(args.min_size)
    except ValueError as error:
        parser.error(f"--min-size: {error}")
    # An empty path would become the current folder, so it is checked separately.
    if not args.path or not os.path.isdir(long_path(args.path)):
        parser.error(f"PATH is not an existing folder: {args.path}")
    # scan only counts unreadable folders, so an unreadable PATH would look like an empty one.
    try:
        os.scandir(long_path(args.path)).close()
    except OSError as error:
        parser.error(f"cannot read PATH: {error.strerror}")

    # Older consoles cannot print every character. Escape those instead of crashing.
    sys.stdout.reconfigure(errors="backslashreplace")

    result = scan(args.path, args.top, min_size)
    print(json.dumps(result, indent=2) if args.json else format_report(result))


if __name__ == "__main__":
    main()
