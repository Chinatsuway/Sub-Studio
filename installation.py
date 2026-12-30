import hashlib
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
PORTABLE = (BASE / "runtime/python.exe").is_file()


def service_id():
    digest = hashlib.sha256(os.path.normcase(str(BASE)).encode("utf-8"))
    for file in sorted(BASE.glob("*.py"), key=lambda p: p.name):
        digest.update(file.read_bytes())
    return digest.hexdigest()
