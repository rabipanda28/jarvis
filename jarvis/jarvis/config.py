import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.split(" #")[0].strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


load_env()
DATA = Path(os.environ.get("JARVIS_DATA", ROOT / "data"))
MODEL = os.environ.get("JARVIS_MODEL", "claude-sonnet-5-5")
TZ = os.environ.get("JARVIS_TZ", "UTC")
MAX_USD = float(os.environ.get("JARVIS_MAX_USD_PER_RUN", "0.50"))
ACCOUNT = os.environ.get("JARVIS_ACCOUNT", "")
USER_NAME = os.environ.get("JARVIS_USER_NAME") or "the user"
ROLE = os.environ.get("JARVIS_ROLE") or "a technology professional"
TOPICS = os.environ.get("JARVIS_TOPICS") or "topics in your field"
