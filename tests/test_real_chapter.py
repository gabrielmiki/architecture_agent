"""Local-only check: ingest the real Chapter 2.

Runs only where the books exist (the owner's machine) and is skipped elsewhere.
It asserts structure, never book text, so nothing from the book enters git.
Run with `-s` to see how many line-end hyphens were resolved.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from architecture_agent.config import sources_path

pytestmark = pytest.mark.skipif(
    not sources_path().exists(), reason="the book sources are not on this machine"
)


def test_real_chapter_2_is_extracted_and_cleaned(tmp_path):
    env = {**os.environ, "ARCH_AGENT_DATA": str(tmp_path)}
    ingest = Path(sys.executable).parent / "ingest"

    result = subprocess.run(
        [str(ingest), "ch02"], env=env, capture_output=True, text=True
    )

    assert result.returncode == 0, result.stderr
    folder = tmp_path / "ingest" / "ch02"
    raw = json.loads((folder / "01_raw.json").read_text())
    clean = json.loads((folder / "02_clean.json").read_text())

    assert len(raw) == 73
    assert [page["page"] for page in clean] == list(range(1, 74))

    clean_text = "\n".join(page["text"] for page in clean)
    assert "learning.oreilly.com" not in clean_text
    assert not re.search(r"^\d{1,2}/\d{1,2}/\d{2}, .* [AP]M ", clean_text, re.M)

    raw_text = "\n".join(page["text"] for page in raw)
    raw_breaks = re.findall(r"\w+-\n\w+", raw_text)
    clean_breaks = re.findall(r"\w+-\n\w+", clean_text)
    assert len(clean_breaks) < len(raw_breaks) / 10

    # Counts only: never print book text.
    print(f"\nline-end hyphens: {len(raw_breaks)} raw -> {len(clean_breaks)} left")
