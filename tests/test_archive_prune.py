import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

import archive_prune

NOW = datetime(2024, 5, 1, 12, 0, tzinfo=timezone.utc)


class DurationTests(unittest.TestCase):
    def test_days(self):
        self.assertEqual(archive_prune.parse_duration('30d'), timedelta(days=30))

    def test_hours_and_minutes(self):
        self.assertEqual(archive_prune.parse_duration('12h'), timedelta(hours=12))
        self.assertEqual(archive_prune.parse_duration('90m'), timedelta(minutes=90))

    def test_plain_number_is_days(self):
        self.assertEqual(archive_prune.parse_duration('7'), timedelta(days=7))

    def test_zero_is_rejected(self):
        with self.assertRaises(ValueError):
            archive_prune.parse_duration('0d')

    def test_invalid_text_is_rejected(self):
        with self.assertRaises(ValueError):
            archive_prune.parse_duration('soon')


class ArchiveFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def write_archive(self, name, age_days, content=b'backup'):
        path = self.root / name
        path.write_bytes(content)
        stamp = (NOW - timedelta(days=age_days)).timestamp()
        os.utime(path, (stamp, stamp))
        return path


class SelectTests(ArchiveFixture):
    def test_keeps_newest_even_when_old(self):
        self.write_archive('a.sqlite', 100)
        self.write_archive('b.sqlite', 90)
        self.write_archive('c.sqlite', 80)
        archives = archive_prune.collect_archives(self.root)
        selected = archive_prune.select_for_prune(archives, timedelta(days=30), keep=2, now=NOW)
        self.assertEqual([item.path.name for item in selected], ['a.sqlite'])

    def test_skips_young_archives(self):
        self.write_archive('old.sqlite', 100)
        self.write_archive('new.sqlite', 10)
        archives = archive_prune.collect_archives(self.root)
        selected = archive_prune.select_for_prune(archives, timedelta(days=30), keep=0, now=NOW)
        self.assertEqual([item.path.name for item in selected], ['old.sqlite'])

    def test_ignores_other_extensions_and_directories(self):
        self.write_archive('notes.txt', 100)
        (self.root / 'nested.sqlite').mkdir()
        self.assertEqual(archive_prune.collect_archives(self.root), [])

    def test_negative_keep_is_rejected(self):
        archives = archive_prune.collect_archives(self.root)
        with self.assertRaises(ValueError):
            archive_prune.select_for_prune(archives, timedelta(days=30), keep=-1, now=NOW)


class DeleteTests(ArchiveFixture):
    def test_dry_run_preserves_files(self):
        path = self.write_archive('old.sqlite', 100, b'12345')
        archives = archive_prune.collect_archives(self.root)
        removed, freed = archive_prune.delete_archives(archives, dry_run=True)
        self.assertTrue(path.exists())
        self.assertEqual(freed, 5)
        self.assertEqual(removed, [str(path)])

    def test_real_delete_removes_file(self):
        path = self.write_archive('old.sqlite', 100, b'12345')
        archives = archive_prune.collect_archives(self.root)
        removed, freed = archive_prune.delete_archives(archives, dry_run=False)
        self.assertFalse(path.exists())
        self.assertEqual(freed, 5)
        self.assertEqual(removed, [str(path)])


class CliTests(ArchiveFixture):
    def test_json_dry_run(self):
        old = self.write_archive('old.sqlite', 100)
        self.write_archive('new.sqlite', 1)
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = archive_prune.main([
                str(self.root),
                '--older-than',
                '30d',
                '--keep',
                '1',
                '--dry-run',
                '--json',
            ])
        self.assertEqual(code, 0)
        payload = json.loads(buffer.getvalue())
        self.assertTrue(payload['dry_run'])
        self.assertEqual(payload['selected'], 1)
        self.assertEqual(payload['removed'], [str(old)])
        self.assertTrue(old.exists())

    def test_bad_duration_exits(self):
        with self.assertRaises(SystemExit) as caught:
            archive_prune.main([str(self.root), '--older-than', 'bad'])
        self.assertEqual(caught.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
