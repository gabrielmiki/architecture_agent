"""Turning text into vectors, so passages can be searched by meaning (ADR 0002).

The real embedder is all-MiniLM-L12-v2. It needs a one-time download of its
weights, so the tests use `WordBagEmbedder` instead: it needs nothing and
gives the same answer every time. Both keep the `Embedder` interface.
"""

import hashlib
import math
import re
from typing import Protocol

from architecture_agent import config


class Embedder(Protocol):
    dimensions: int  # the length of each vector
    max_tokens: int  # the model reads no more than this; the rest is cut off

    def count_tokens(self, text: str) -> int:
        """How many tokens the model would read, to compare with max_tokens."""
        ...

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One unit-length vector for each text: close vectors mean close meanings."""
        ...


class MiniLmEmbedder:
    """all-MiniLM-L12-v2, run locally. The weights are downloaded on first use."""

    MODEL = "sentence-transformers/all-MiniLM-L12-v2"

    def __init__(self) -> None:
        from sentence_transformers import SentenceTransformer  # slow to import

        self.model = SentenceTransformer(self.MODEL)
        dimensions = self.model.get_embedding_dimension()
        max_tokens = self.model.max_seq_length
        if dimensions is None or max_tokens is None:
            raise RuntimeError(f"{self.MODEL} does not say its vector size or input limit")
        self.dimensions = dimensions
        self.max_tokens = max_tokens

    def count_tokens(self, text: str) -> int:
        return len(self.model.tokenizer(text)["input_ids"])  # with its start and end marks

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self.model.encode(texts, normalize_embeddings=True).tolist()


class WordBagEmbedder:
    """A stand-in for the tests: each word counts toward one slot of the
    vector, so texts that share words are close. A "token" is a word."""

    dimensions = 256
    max_tokens = 90

    def count_tokens(self, text: str) -> int:
        return len(self.words(text))

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self.vector(text) for text in texts]

    @staticmethod
    def words(text: str) -> list[str]:
        return re.findall(r"[a-z0-9]+", text.lower())

    def vector(self, text: str) -> list[float]:
        counts = [0.0] * self.dimensions
        for word in self.words(text):
            slot = int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dimensions
            counts[slot] += 1
        length = math.sqrt(sum(count * count for count in counts)) or 1.0
        return [count / length for count in counts]


# The embedders, by the name ARCH_AGENT_EMBEDDER gives them.
EMBEDDERS: dict[str, type[MiniLmEmbedder] | type[WordBagEmbedder]] = {
    "minilm": MiniLmEmbedder,
    "words": WordBagEmbedder,
}


def embedder_from_environment() -> Embedder:
    """The embedder ARCH_AGENT_EMBEDDER names: the real model unless it is set."""
    name = config.embedder_name()
    if name not in EMBEDDERS:
        raise SystemExit(f"ARCH_AGENT_EMBEDDER must be one of {', '.join(EMBEDDERS)}, not {name!r}")
    return EMBEDDERS[name]()
