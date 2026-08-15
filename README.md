# archive-pruner

Archive Pruner deletes old SQLite backup archives from a directory while preserving the newest N files.

python -m archive_prune old/ --older-than 30d --keep 3 --dry-run
