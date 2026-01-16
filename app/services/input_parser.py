from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass
class ParsedInput:
    raw_text: str
    source_label: str


def parse_text(text: str) -> ParsedInput:
    cleaned = (text or "").strip()
    return ParsedInput(raw_text=cleaned, source_label="Text")


def parse_excel(path: str) -> ParsedInput:
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(str(file_path))

    # Simple, flexible parser: read all sheets and stringify
    xl = pd.read_excel(file_path, sheet_name=None, dtype=str)
    parts: list[str] = []
    for sheet_name, df in xl.items():
        df = df.fillna("")
        parts.append(f"Sheet: {sheet_name}")
        parts.append(df.to_csv(index=False))

    return ParsedInput(raw_text="\n".join(parts).strip(), source_label=f"Excel: {file_path.name}")
