# Disk Usage Finder

[![Tests](https://github.com/JxlienDEV/disk-usage-finder/actions/workflows/test.yml/badge.svg)](https://github.com/JxlienDEV/disk-usage-finder/actions/workflows/test.yml)

A command line tool that finds the largest folders and files under a path.

```
> python disk_usage.py sample --top 5
Total: 31.5 MB in 11 files

Largest folders
    14.3 MB  ####################  videos
     7.4 MB  ##########            backups
     5.1 MB  #######               photos
   882.0 KB  #                     documents
   646.0 KB  #                     projects

Largest files
     9.0 MB  ####################  videos\birthday.mp4
     7.4 MB  #################     backups\old-laptop.zip
     5.3 MB  ############          videos\garden-tour.mp4
     3.2 MB  #######               installer.exe
     2.1 MB  #####                 photos\2025\mountains.jpg
```

The folder `sample` was generated for this example. The largest entry of each list has a full bar, the other bars are relative to it.

## Features

- Shows the largest direct subfolders, each with everything below it
- Shows the largest single files at any depth
- Only reads, never changes or deletes anything
- Does not follow symlinks or Windows junctions, so a linked folder is not counted again
- Skips folders it cannot read and reports how many
- Handles very deep folders and file names the console cannot print
- No dependencies

## Usage

You need [Python](https://www.python.org) 3.11 or newer.

```
git clone https://github.com/JxlienDEV/disk-usage-finder.git
cd disk-usage-finder
python disk_usage.py PATH [--top 10] [--min-size 100MB] [--json]
```

| Option | Meaning |
|---|---|
| `--top` | Number of entries per list, 10 by default |
| `--min-size` | Hides smaller folders and files, for example `500KB` or `1.5GB`. The total still includes them. |
| `--json` | Prints the result as JSON with sizes in bytes |

1 KB is 1024 bytes, as in Windows Explorer. A wrong option or a path that is missing or cannot be read ends with a message and exit code 2.

## What the numbers mean

The tool adds up file sizes. This can differ from the space used on disk:

- A file with several hard links is counted once per link
- Compressed files use less space than their size
- Cloud placeholders, such as online-only OneDrive files, count with their full size but use almost no space

On Windows the sizes come from the folder listing, because opening every file would be slower. They can be out of date for files that are still being written and for files with several hard links.

## How it is built

| Part of `disk_usage.py` | Job |
|---|---|
| `parse_size`, `format_size` | Convert between text like `100MB` and bytes |
| `scan` | Goes through all folders and collects the sizes |
| `format_report` | Turns the result into the text output |
| `main` | Reads the command line options |

`scan` keeps a list of folders it still has to visit. It takes one folder from the list, adds up its files and puts its subfolders on the list, until the list is empty. A function that calls itself for every subfolder would be shorter, but Python stops it after about 1000 levels.

## Tests

```
python -m unittest discover tests
```

GitHub Actions runs the tests on Linux and Windows for every push to `main` and every pull request.

## License

[MIT](LICENSE)
