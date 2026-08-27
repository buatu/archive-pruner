'''Prune old archive files while preserving the newest entries.'''

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_EXTENSIONS = ('.bak', '.db', '.gz', '.sqlite', '.sqlite3', '.tar', '.zip')
_DURATION_UNITS = {'m': 60, 'h': 3600, 'd': 86400}


@dataclass(frozen=True)
class Archive:
    path: Path
    mtime: datetime
    size: int


def parse_duration(value: str) -> timedelta:
    text = value.strip().lower()
    if not text:
        raise ValueError('duration is empty')
    suffix = text[-1]
    if suffix in _DURATION_UNITS:
        number_text = text[:-1]
        factor = _DURATION_UNITS[suffix]
    else:
        number_text = text
        factor = 86400
    if not number_text.isdigit():
        raise ValueError('invalid duration: %s' % value)
    number = int(number_text)
    if number <= 0:
        raise ValueError('duration must be positive')
    return timedelta(seconds=number * factor)


def collect_archives(root: Path, extensions: tuple[str, ...] = DEFAULT_EXTENSIONS) -> list[Archive]:
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError('not a directory: %s' % root)
    archives: list[Archive] = []
    for path in root.iterdir():
        if path.is_symlink() or not path.is_file():
            continue
        if path.suffix.lower() not in extensions:
            continue
        stat = path.stat()
        mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
        archives.append(Archive(path=path, mtime=mtime, size=stat.st_size))
    return archives


def select_for_prune(
    archives: list[Archive],
    older_than: timedelta,
    keep: int,
    now: datetime | None = None,
) -> list[Archive]:
    if older_than <= timedelta(0):
        raise ValueError('older-than must be positive')
    if keep < 0:
        raise ValueError('keep cannot be negative')
    current = now or datetime.now(timezone.utc)
    ordered = sorted(archives, key=lambda item: (item.mtime, item.path.name), reverse=True)
    protected = {item.path for item in ordered[:keep]}
    selected = [
        item
        for item in ordered
        if item.path not in protected and current - item.mtime >= older_than
    ]
    return sorted(selected, key=lambda item: (item.mtime, item.path.name))


def delete_archives(archives: list[Archive], dry_run: bool) -> tuple[list[str], int]:
    removed: list[str] = []
    freed = 0
    for archive in archives:
        if not dry_run:
            try:
                archive.path.unlink()
            except FileNotFoundError:
                continue
        removed.append(str(archive.path))
        freed += archive.size
    return removed, freed


def build_report(
    root: Path,
    older_than: timedelta,
    keep: int,
    dry_run: bool,
    now: datetime | None = None,
) -> dict:
    archives = collect_archives(root)
    selected = select_for_prune(archives, older_than, keep, now=now)
    removed, freed = delete_archives(selected, dry_run)
    return {
        'root': str(root),
        'older_than_seconds': int(older_than.total_seconds()),
        'keep': keep,
        'dry_run': dry_run,
        'matched': len(archives),
        'selected': len(selected),
        'removed': removed,
        'freed_bytes': freed,
    }


def print_report(report: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, indent=2, sort_keys=True))
        return
    action = 'would remove' if report['dry_run'] else 'removed'
    print('%s: %d archive(s), %d selected' % (report['root'], report['matched'], report['selected']))
    for path in report['removed']:
        print('%s %s' % (action, path))
    state = 'reclaimable' if report['dry_run'] else 'reclaimed'
    print('%d bytes %s' % (report['freed_bytes'], state))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='archive-prune',
        description='Delete old archives while keeping the newest files.',
    )
    parser.add_argument('root', type=Path, help='directory containing archive files')
    parser.add_argument('--older-than', required=True, metavar='AGE', help='minimum age, such as 30d, 12h, or 90m')
    parser.add_argument('--keep', type=int, default=1, help='newest files to preserve (default: 1)')
    parser.add_argument('--dry-run', action='store_true', help='report deletions without removing files')
    parser.add_argument('--json', action='store_true', help='print a machine-readable report')
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        older_than = parse_duration(args.older_than)
        report = build_report(args.root, older_than, args.keep, args.dry_run)
    except (ValueError, NotADirectoryError) as exc:
        parser.error(str(exc))
    print_report(report, args.json)
    return 0


if __name__ == '__main__':
    sys.exit(main())
