"""Take edits made in the Excel workbook back into the CSV files.

python tools/requirements/from_xlsx.py [WORKBOOK] [--dry-run]

Shows every changed cell, writes tools/requirements/data/*.csv, then checks them. Afterwards add a line to the
sheet Changes (or changes.csv) and run build.py. Close the workbook in Excel first.
"""
import argparse, pathlib, sys
from build import BOOK, DATA, difference, read_book, read_csv, self_check, write_csv


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0]); p.add_argument('book', nargs='?', type=pathlib.Path, default=BOOK); p.add_argument('--data', type=pathlib.Path, default=DATA); p.add_argument('--dry-run', action='store_true'); a = p.parse_args()
    old = read_csv(a.data); new, _ = read_book(a.book); diff = difference(old, new)
    print('\n'.join(diff) or 'No differences')
    if diff and not a.dry_run: write_csv(new, a.data); print(f'{len(diff)} differences written to {a.data}')
    err = self_check(new)
    if err: print('\nTo be corrected before the build:\n' + '\n'.join(err))
    return bool(err)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); sys.exit(main())
