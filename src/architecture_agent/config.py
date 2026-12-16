"""The one place for the project's settings: where the books are, where
generated data goes, where the owner's review files live, which models are
used and what they cost, and how Claude is reached.

Each path can be overridden with an environment variable (the tests do this).
The books stay outside the repo; `data/` is inside it but gitignored;
`review/` is inside it and committed.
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


def review_path() -> Path:
    """Folder of the owner's review files (committed, unlike data/)."""
    return Path(os.environ.get("ARCH_AGENT_REVIEW", REPO_ROOT / "review"))


def notes_path() -> Path:
    """Folder of the owner's how-to notes (committed)."""
    return Path(os.environ.get("ARCH_AGENT_NOTES", REPO_ROOT / "notes"))


def skills_path() -> Path:
    """Folder of the agent's skills (committed)."""
    return Path(os.environ.get("ARCH_AGENT_SKILLS", REPO_ROOT / "skills"))


def knowledge_path() -> Path:
    """The knowledge base's SQLite file (gitignored with the rest of data/)."""
    return data_path() / "knowledge.sqlite"


def eval_path() -> Path:
    """The evaluation set (committed): the questions every stage is scored on."""
    return Path(os.environ.get("ARCH_AGENT_EVAL", REPO_ROOT / "eval" / "questions.yaml"))


def results_path() -> Path:
    """Folder of the evaluation runs, one file per stage (gitignored, as the
    answers rest on the book)."""
    return data_path() / "evaluation"


# The models, named in one place. Sonnet answers by default; Haiku is for
# decisions a cheap model can make; Opus is kept for evaluation runs.
DEFAULT_MODEL = "claude-sonnet-5-5"
CHEAP_MODEL = "claude-haiku-5-5"
EVALUATION_MODEL = "claude-opus-5-5"

# US dollars per million tokens: (input, output). The gateway prices every
# call with this table, so a model missing from it cannot be called.
# claude-sonnet-5 is here because the API may hand a refused request to it.
# Haiku's price holds for prompts up to 100K tokens; longer ones cost more.
PRICES_PER_MILLION = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}


# How many passages a search brings back at Stage 2. One setting: change it
# only after looking at the evaluation scores.
RECALL_PASSAGES = 5

# The most sections the semantic layer brings in by naming concepts (Stage 3);
# the search still adds its own. A common concept such as "view" would
# otherwise pull in half the book.
RESOLVED_SECTIONS = 5

# How many of a session's latest turns the model sees, word for word (Stage 2).
CONTEXT_TURNS = 3


def script_path() -> Path | None:
    """The scripted responder's replies, when the tests stand in for the model."""
    script = os.environ.get("ARCH_AGENT_SCRIPT")
    return Path(script) if script else None


def embedder_name() -> str:
    """Which embedder turns text into vectors: the name in ARCH_AGENT_EMBEDDER,
    "minilm" (the real model) when it is not set. The embedder module knows the names."""
    return os.environ.get("ARCH_AGENT_EMBEDDER", "minilm")


def responder_name() -> str:
    """How Claude is reached when no script stands in for it: the name in
    ARCH_AGENT_RESPONDER, "api" when it is not set. The gateway knows the names."""
    return os.environ.get("ARCH_AGENT_RESPONDER", "api")
