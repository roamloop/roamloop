"""Internal reader for verify_xlsx_edit. Receives workbook bytes on stdin."""
import io
import json
from pathlib import Path
import sys
import zipfile

# The adapter provides its own fixed A04 library path. Isolated mode excludes
# the working directory, PYTHONPATH, site packages and user startup files.
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import audit


class Workbook:
    """Give audit.read a read-only, memory-backed subset of pathlib.Path."""

    suffix = ".xlsx"

    def __init__(self, data):
        self.data = data
        self.st_size = len(data)

    def stat(self):
        return self

    def read_bytes(self):
        return self.data


def unpack(data):
    # Bound element counts before A04 expands XML into Python objects.
    # A04 additionally checks XML declarations, depth, duplicate entries,
    # archive paths and encryption. No archive member is written to disk.
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        entries = book.infolist()
        if len(entries) > 512 or sum(e.file_size for e in entries) > 2 * audit.LIMIT:
            raise ValueError()
        tags = 0
        for entry in entries:
            if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError()
            if entry.filename.lower().endswith((".xml", ".rels")):
                tags += book.read(entry).count(b"<")
                if tags > 280_000:
                    raise ValueError()
    return audit.read(Workbook(data))[1]


def main():
    stream = sys.stdin.buffer
    size = int.from_bytes(stream.read(4), "big")
    if not 0 < size <= audit.LIMIT:
        raise ValueError()
    original = stream.read(size)
    edited = stream.read(audit.LIMIT + 1)
    if len(original) != size or not 0 < len(edited) <= audit.LIMIT:
        raise ValueError()
    sys.stdout.reconfigure(encoding="utf-8")
    json.dump([unpack(original), unpack(edited)], sys.stdout,
              ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(2)
