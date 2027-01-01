import hashlib
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
PORTABLE = (BASE / "runtime/python.exe").is_file()


def editor_port(value=None):
    raw = os.environ.get("SUBSTUDIO_PORT", "18470") if value is None else str(value)
    if raw.strip().isdecimal() and 1 <= int(raw) <= 65535:
        return int(raw)
    raise ValueError("SUBSTUDIO_PORT 应为 1 到 65535 之间的整数。")


def service_id():
    digest = hashlib.sha256(os.path.normcase(str(BASE)).encode("utf-8"))
    for file in sorted(BASE.glob("*.py"), key=lambda p: p.name):
        digest.update(file.read_bytes())
    return digest.hexdigest()
