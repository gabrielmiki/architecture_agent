# Stage 3 results and follow-up issues

For you to post: the first section as a comment on T4 (or on #2 until the tickets exist), then the two issues. Posting from the development machine is refused by GitHub (managed account).

---

## Comment: Stage 3 scored against Stage 2 (T4)

`ARCH_AGENT_RESPONDER=cli uv run evaluate stage_03`, real model, 15 questions. Saved in `data/evaluation/stage_03.json`.

| | recall | precision | cost |
|---|---|---|---|
| Stage 1 (whole chapter) | 0.82 | 0.40 | $1.33 |
| Stage 2 (search) | 0.47 | 0.51 | $0.19 |
| Stage 3 (concepts and cards) | 0.71 | 0.56 | $0.47 |

Stage 3 recovers most of the recall Stage 2 lost (+0.24) and gains a little precision (+0.06), at about a third of Stage 1's cost.

**Per question against Stage 2.** Better (9): ch01:1 (0.67 to 1.00), ch01:2 (0 to 0.50), ch01:4 (0 to 0.67), ch01:5 (0.50 to 1.00), ch01:6 (0 to 0.67), ch02:5 (0.50 to 0.75), ch02:6 (0.33 to 0.67), ch02:7 (0.33 to 0.67). Same (6): ch01:3, ch02:1, ch02:3, own:1, own:2 and the two below. ch01:4 and ch01:6 are questions where Stage 2 cited nothing and Stage 3 now cites.

**The two that did not improve:**

- **ch02:2** (UML class diagram and the module styles): the expected sections exist and mention UML (1.4.2 is titled "Unified Modeling Language", 2.3.4 is the UML notation for generalization). The search ranks them 4th (1.4.2), 5th (2.3.5) and 8th (2.3.4) by section, but only the top 5 passages (3 sections) are kept, so all fell just outside. "UML" and "class diagram" are not concept or card names, so resolving has nothing to match: the concepts matched were generic ones ("architecture style", "module", "module style"). The sections it did cite (2.2.4, 2.1.4, 2.4.4) are notation sections of other styles that also mention UML, so the expected list is narrow. Cause: retrieval depth and wording, not the semantic layer.
- **ch02:4** (commercial off-the-shelf modules): the book's text never discusses these. They appear only inside the discussion questions themselves (1.7 question 2, 2.8 question 4). The expected sections are the owner's own reasoning (confidence "low"). The model cited nothing in both stages. Cause: the book has no direct answer, so the expected list needs a review.

**Also seen in one real run** ("difference between a module view and a style"): the cap of 5 resolved sections let the generic concept `module` take the last slot, so `module-view` and `view` added nothing. The answer was still right because the Module Views card brought its sections past the cap. See the first issue below.

The "viewtype" word is not used by any ingested chapter, so the question was worded "module view". A "viewtype" concept should be added only when a chapter defines it.

Suggested follow-ups, beyond the two issues below: raise `RECALL_PASSAGES` (for example to 10) and re-score; review the expected sections of ch02:2 and ch02:4.

---

## Issue 1: Semantic layer: prefer the longest matching name

Label: `needs-triage`. Parent: #2 (Stage 3 follow-up).

When a question names a multi-word concept, the shorter names inside it also match. "What is the difference between a module view and a style?" resolved `concept:module` (section I.1) as well as `concept:module-view` and `concept:view`. `concept:module` took the last of the 5 section slots, so `module-view` and `view` got "nothing added".

Wanted: when a longer name matches, do not also match a shorter name that appears only inside it.

Acceptance criteria:

- [ ] A question naming "module view" resolves to `module-view` and not also to `module`, unless "module" is named elsewhere in the question
- [ ] A question naming only "module" still resolves to it
- [ ] The `resolve` span shows the change
- [ ] Stage 3 is re-scored and compared with 0.71 / 0.56

---

## Issue 2: Semantic layer: match by meaning, as a fallback for wording like "UML"

Label: `needs-triage`. Parent: #2 (Stage 3 follow-up).

Resolving is plain word matching on names and synonyms. A question worded differently from every name ("How does a UML class diagram relate to the module styles?") resolves only generic concepts, or none, and reaches the right sections only if the search finds them. This was decided as a later ticket, to add only if the evaluation showed misses it would fix.

Wanted: when the words match no concept or card (or only generic ones), compare the question with the names and definitions by meaning (the same MiniLM embeddings as the search) and resolve to the closest ones above a threshold.

Open questions:

- Which threshold, and does it stay quiet on questions that name nothing?
- Does it resolve to concepts, cards, or both?
- Note: ch02:2 may be fixed by a deeper search alone (its expected sections rank 4th to 8th). Check with `RECALL_PASSAGES` raised before building this.

Acceptance criteria:

- [ ] A question with no matching name resolves to the closest concept or card by meaning, and the `resolve` span says it was matched by meaning
- [ ] A question that names a concept still resolves by name, exactly as today
- [ ] A question near nothing resolves to nothing, and the turn is the same as without this
- [ ] Stage 3 is re-scored; the comment says whether ch02:2 improved and why
