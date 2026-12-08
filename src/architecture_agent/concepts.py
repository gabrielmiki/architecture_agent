"""Step 7: the concepts a chapter defines, proposed by the model.

The model reads the whole chapter and proposes every term the chapter
defines, with a quote of the definition. Code then:
- puts a numbered list item's term back at the start of a quote that
  starts right after it ("1. Informal notations. Views are ...").
- keeps only the proposals whose quote names the term: a definition names
  what it defines, so a quote that never mentions the term cannot be its
  definition. The dropped proposals are kept in a file of their own, for
  the review page.
- merges proposals that share a name: when one's name or synonym is
  another's name or synonym, they are the same concept.
- gives a concept the name it already has in another chapter, so the
  same concept has the same id (`concept:view`) everywhere. That happens
  only when this chapter calls it by that name too: another chapter's
  synonyms are never matched, as they may mean something else here. Those
  concepts are also shown to the model, so a term that means the same under
  a different name can be given the known name, with its own as a synonym.

The other chapters' files are not changed.
"""

import re
from typing import NamedTuple

from architecture_agent.gateway import ModelGateway, Request
from architecture_agent.model import Concept, ProposedConcept, Section, concept_id
from architecture_agent.quote_check import normalise

SYSTEM = """\
You list the concepts one chapter of a book on documenting software \
architectures defines, for a glossary.

You get the chapter's sections, each headed by its id in square brackets. \
Propose a concept only where the chapter actually defines a term: says what \
the term is or means. A term that is only used, or only described in passing, \
is not a concept. Propose each term once.

For each concept:
- name: the term in the singular, lower case unless it is a proper name.
- synonyms: other names the chapter uses for the same term; often none.
- definition.text: one or two sentences in your own words. Do not copy the book.
- definition.quote: the sentence that defines the term, at most 40 words, \
copied character for character from one section. It must contain the term.
- definition.section_id: the id of the section the quote comes from.
- sections: the ids of the sections that define or explain the term."""


def concepts_schema(section_ids: list[str]) -> dict:
    """The JSON schema of the model's reply: a list of proposed concepts."""
    section_id = {"type": "string", "enum": section_ids}
    definition = {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "quote": {"type": "string"},
            "section_id": section_id,
        },
        "required": ["text", "quote", "section_id"],
        "additionalProperties": False,
    }
    concept = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "synonyms": {"type": "array", "items": {"type": "string"}},
            "definition": definition,
            "sections": {"type": "array", "items": section_id},
        },
        "required": ["name", "synonyms", "definition", "sections"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"concepts": {"type": "array", "items": concept}},
        "required": ["concepts"],
        "additionalProperties": False,
    }


KNOWN_CONCEPTS = """\
Concepts other chapters define, with their synonyms in brackets. If a term \
here means the same as one of these, give it that name, and the name the \
chapter uses as a synonym:
"""


def chapter_prompt(sections: list[Section], known: list[Concept]) -> str:
    parts = [
        f"[{section['id']}] {section['number']} {section['title']}\n{section['text']}"
        for section in sections
    ]
    if known:
        listed = [
            f"- {c['name']} ({', '.join(c['synonyms'])})" if c["synonyms"] else f"- {c['name']}"
            for c in known
        ]
        parts.append(KNOWN_CONCEPTS + "\n".join(listed))
    return "\n\n".join(parts)


def quote_names_concept(proposed: ProposedConcept) -> bool:
    """True if the defining quote contains the name or one of its synonyms.
    Compared like the quote check does, and ignoring case: "Views are ..."
    names "view"."""
    quote = normalise(proposed["definition"]["quote"]).lower()
    names = [proposed["name"], *proposed["synonyms"]]
    return any(normalise(name).lower() in quote for name in names)


# A numbered list item that opens with a term: "1. Informal notations. Views
# are depicted ...". The term has no full stop of its own.
LIST_TERM = re.compile(r"^\d+\. ([^.]+)\. (.+)$", re.MULTILINE)


def with_list_term(proposed: ProposedConcept, sections: list[Section]) -> ProposedConcept:
    """The proposal with its list item's term put back at the start of the
    quote, when the quote starts right after that term: "Views are depicted
    ..." becomes "Informal notations. Views are depicted ...".

    The book defines terms this way in numbered lists, and a quote without
    the term would be dropped for not naming it."""
    definition = proposed["definition"]
    if quote_names_concept(proposed):
        return proposed
    quote = normalise(definition["quote"])
    # An unknown section is left to the quote check, which reports it.
    texts = [s["text"] for s in sections if s["id"] == definition["section_id"]]
    for term, rest in LIST_TERM.findall("\n".join(texts)):
        rest = normalise(rest)
        if quote.startswith(rest) or rest.startswith(quote):
            quote_with_term = f"{term}. {definition['quote']}"
            return {**proposed, "definition": {**definition, "quote": quote_with_term}}
    return proposed


def name_key(name: str) -> str:
    """How names are compared: case and spacing ignored."""
    return " ".join(name.lower().split())


def names_of(concept: ProposedConcept) -> set[str]:
    return {name_key(name) for name in [concept["name"], *concept["synonyms"]]}


def merge(base: ProposedConcept, other: ProposedConcept) -> ProposedConcept:
    """`base` with `other`'s names as synonyms and its sections added.
    `base` keeps its name and its definition."""
    synonyms = list(base["synonyms"])
    seen = names_of(base)
    for name in [other["name"], *other["synonyms"]]:
        if name_key(name) not in seen:
            synonyms.append(name)
            seen.add(name_key(name))
    sections = base["sections"] + [s for s in other["sections"] if s not in base["sections"]]
    return {**base, "synonyms": synonyms, "sections": sections}


def merge_duplicates(proposed: list[ProposedConcept]) -> list[ProposedConcept]:
    """One concept per term, in the order the terms were first proposed."""
    merged: list[ProposedConcept] = []
    for concept in proposed:
        for i, earlier in enumerate(merged):
            if names_of(earlier) & names_of(concept):
                merged[i] = merge(earlier, concept)
                break
        else:
            merged.append(concept)
    return merged


def take_known_name(concept: ProposedConcept, known: list[Concept]) -> ProposedConcept:
    """The concept under the name another chapter gave it, when this chapter
    calls it by that name too: its name or one of its synonyms is the other
    concept's name.

    Only the other concept's name is matched, never its synonyms: "view" may
    be a synonym of "database view" there and mean something else here. The
    concept keeps its own definition and sections, which are in this
    chapter, and its synonyms are this chapter's other names for it."""
    own_names = [concept["name"], *concept["synonyms"]]
    for other in known:
        for name in own_names:
            if name_key(name) == name_key(other["name"]):
                synonyms = [n for n in own_names if name_key(n) != name_key(name)]
                return {**concept, "name": other["name"], "synonyms": synonyms}
    return concept


class ChapterConcepts(NamedTuple):
    concepts: list[Concept]
    dropped: list[ProposedConcept]  # proposals whose quote does not name the term


def build_concepts(
    chapter: str, sections: list[Section], known: list[Concept], gateway: ModelGateway
) -> ChapterConcepts:
    """The concepts the chapter defines: one model call for the whole chapter.
    `known` holds the concepts of the other chapters already ingested."""
    output = gateway.ask_json(
        Request(
            task=f"concepts:{chapter}",
            system=SYSTEM,
            prompt=chapter_prompt(sections, known),
            schema=concepts_schema([section["id"] for section in sections]),
        )
    )
    proposed = [with_list_term(p, sections) for p in output["concepts"]]
    kept = [p for p in proposed if quote_names_concept(p)]
    dropped = [p for p in proposed if not quote_names_concept(p)]
    # Merge within the chapter first, so a known name wins over whichever
    # name the chapter proposed first. Then merge again: two concepts that
    # took the same known name are one concept.
    merged = merge_duplicates(kept)
    named = merge_duplicates([take_known_name(p, known) for p in merged])
    concepts = [Concept(id=concept_id(p["name"]), **p) for p in named]
    return ChapterConcepts(concepts, dropped)
