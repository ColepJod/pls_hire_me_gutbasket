"""The knowledge base: one YAML file per entry in kb/ (id, topic, text)."""
from dataclasses import dataclass
from pathlib import Path

import yaml

from brew_buddy import config

KB_DIR = config.ROOT / "kb"


@dataclass(frozen=True)
class Entry:
    id: str
    topic: str
    text: str
    raw: str  # the file's text exactly as baseline.py reads it, pasted into the prompt as is


def load_entries(kb_dir: Path = KB_DIR) -> list[Entry]:
    """Every file in kb/, in the same sorted order as baseline.py's sorted(glob("kb/*"))."""
    entries = []
    for path in sorted(kb_dir.glob("*")):
        raw = path.read_text(encoding="utf-8")
        data = yaml.safe_load(raw)
        entries.append(Entry(id=str(data["id"]), topic=str(data["topic"]),
                             text=str(data["text"]), raw=raw))
    return entries


def context_text(entries: list[Entry], ids: list[str]) -> str:
    """The KB block for the prompt, formatted exactly like baseline.load_kb() (raw file text
    plus a newline, in file order), but holding only the given entries."""
    wanted = set(ids)
    unknown = wanted - {entry.id for entry in entries}
    if unknown:
        raise KeyError(f"no KB entry with id {sorted(unknown)}")
    return "".join(entry.raw + "\n" for entry in entries if entry.id in wanted)
