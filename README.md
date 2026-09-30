# archive-pruner

Archive Pruner deletes old SQLite backup archives from a directory while preserving the newest N files. It uses file modification times, ignores non-archive extensions, and does not follow symlinks.

python -m archive_prune old/ --older-than 30d --keep 3 --dry-run

The newest N files are always protected, even when they are older than the age threshold. Remove --dry-run to delete the files. Add --json for a machine-readable report.

```
would remove old/backup-2024-01-01.sqlite
123456 bytes reclaimable
```
