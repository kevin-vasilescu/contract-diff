"""Bundled sample API pairs."""

from __future__ import annotations

from pathlib import Path

SAMPLES_DIR = Path(__file__).parent / "data" / "samples"


def write_samples(out: Path) -> list[Path]:
    """Copy the bundled sample pairs into ``out``; return the written files."""
    written: list[Path] = []
    for src in sorted(SAMPLES_DIR.rglob("*")):
        if src.is_file():
            dest = out / src.relative_to(SAMPLES_DIR)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(src.read_bytes())
            written.append(dest)
    return written
