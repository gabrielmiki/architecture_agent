"""The one place that says where the books are and where generated data goes.

Both paths can be overridden with environment variables (the tests do this).
The books stay outside the repo; `data/` is inside it but gitignored.
"""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# The chapters were downloaded from Google Drive, which wraps them in a dated
# export folder ("...-20261201T140052Z-1-001"). Set ARCH_AGENT_SOURCES if the
# books live somewhere else.
DEFAULT_SOURCES = (
    REPO_ROOT.parent
    / "architecture-theory"
    / "documenting-software-architecture"
    / "documenting-software-architecture-20261201T140052Z-1-001"
    / "documenting-software-architecture"
)


def sources_path() -> Path:
    """Folder holding the chapter PDFs of Documenting Software Architectures."""
    return Path(os.environ.get("ARCH_AGENT_SOURCES", DEFAULT_SOURCES))


def data_path() -> Path:
    """Folder where every generated file goes (gitignored)."""
    return Path(os.environ.get("ARCH_AGENT_DATA", REPO_ROOT / "data"))
