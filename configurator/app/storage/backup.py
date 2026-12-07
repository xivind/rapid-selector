"""A consistent copy of the database, streamed to stdout:
    docker compose exec -T configurator python -m app.storage.backup > configurator.sqlite
Uses SQLite's backup API on a read-only connection, so the file in use is never written."""

import sqlite3
import sys
import tempfile
from pathlib import Path

DEFAULT_PATH = Path("/data/configurator.sqlite")


def main(argv: list[str] | None = None, out=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    source_path = Path(argv[0]) if argv else DEFAULT_PATH
    out = out if out is not None else sys.stdout.buffer
    source = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
    with tempfile.TemporaryDirectory() as work:
        copy_path = Path(work) / "copy.sqlite"
        copy = sqlite3.connect(copy_path)
        source.backup(copy)
        copy.close()
        source.close()
        out.write(copy_path.read_bytes())
    out.flush()


if __name__ == "__main__":  # pragma: no cover
    main()
