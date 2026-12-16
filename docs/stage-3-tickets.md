# Stage 3 tickets: semantic layer

Parent: #2 (stories 16, 17, 18). Source: the spec, the Stage 3 line in `PLAN.md`, and the Stage 2 evaluation (recall 0.47, precision 0.51).

Intent: before the vector search, resolve the question to the concepts and cards it names (canonical names and synonyms). Those items bring their defining sections into the prompt, so a question worded differently from the book still reaches the right sections. This targets the Stage 2 wording-gap misses (ch01:6, ch02:2, ch02:4).

Order: T1 → T2 → T3 → T4. T1 can start now.

Decided: resolution is plain word matching on names and synonyms (whole word, ignoring case and plural), with no model call. Matching by meaning is a later ticket, only if the evaluation shows misses it would fix.

---

## T1: Semantic layer: resolve the question to concepts (Stage 3)

Label: `ready-for-agent`. Parent: #2. Blocked by: none.

### What to build

A new Stage 3 (`stage_03_semantic_layer.py`, readable as a diff of `stage_02_memory.py`). The question is resolved to the concepts it names, by canonical name or synonym. The sections that define those concepts are recalled alongside the search hits (resolved sections first, no duplicates), and the trace shows a `resolve` span. Concepts are read through the backend contract.

Deferred: cards (T2), the viewtype-versus-style distinction (T3), scoring (T4), matching by meaning.

### Acceptance criteria

- [ ] A synonym and a canonical name reach the same concept and the same sections
- [ ] The `resolve` span shows what was resolved and which sections it added
- [ ] A question that names no concept behaves exactly like Stage 2
- [ ] Only a shown section can be cited, as before
- [ ] Reading concepts is covered by the backend contract tests

---

## T2: Semantic layer: resolve the question to cards

Label: `ready-for-agent`. Parent: #2. Blocked by: T1.

### What to build

"layered" resolves to the layered style card. Style and viewtype cards are matched by name and synonym and read through the backend contract. The card goes in the prompt as structured fields, its sections are shown and citable, and the `resolve` span lists cards as well.

Deferred: the viewtype-versus-style distinction (T3); any skill that uses cards (Stage 4).

### Acceptance criteria

- [ ] A question naming a style puts that style's card and sections in the prompt
- [ ] The card's fields are in the prompt and its sections are citable
- [ ] Only approved cards are ever shown
- [ ] With no card matched, the turn is the same as after T1

---

## T3: Semantic layer: keep the viewtype-versus-style distinction

Label: `ready-for-human`. Parent: #2. Blocked by: T2.

### What to build

Asking "what is the difference between a module view and a style?" resolves both and puts both definitions side by side, each labelled so they cannot be confused. Both defining sections are shown and citable. When a question resolves to several concepts or cards, each keeps its own definition and sections.

The ingested chapters (ch01, ch02, part1, prologue) never use the word "viewtype", so the question is worded with the book's own terms ("module view"). Add a "viewtype" concept only when a chapter defines it.

Deferred: a general compare skill (Stage 4).

### Acceptance criteria

- [ ] Both concepts' definitions are in the prompt, each labelled
- [ ] Both defining sections are shown and citable
- [ ] One real run is read by the owner, who confirms the book's distinction is kept

---

## T4: Score Stage 3 against Stage 2

Label: `ready-for-human`. Parent: #2. Blocked by: T3.

### What to build

The owner runs `ARCH_AGENT_RESPONDER=cli uv run evaluate stage_03` with the real model (it costs money). The table is compared with Stage 2 (0.47 / 0.51) and Stage 1 (0.82 / 0.40) in a comment, with an explanation of the wrong questions. Any fix becomes its own issue (for example raising `RECALL_PASSAGES`, reviewing the expected sections of ch01:6, ch02:2 and ch02:4, or matching by meaning).

### Acceptance criteria

- [ ] The evaluation runs and saves `data/evaluation/stage_03.json`
- [ ] A comment shows the three-stage table
- [ ] The comment says whether ch01:6, ch02:2 and ch02:4 improved, and why or why not
- [ ] `PLAN.md` Stage 3 is ticked
