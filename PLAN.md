# Architecture Agent: plan

An agent that helps me study software architecture and apply it to my projects. It is built by following the progression of the [Harness Engineering for AI Agents](../agent_harness_course/) course, in a lighter form. Its knowledge base starts with *Documenting Software Architectures: Views and Beyond* (2nd ed.) only, ingested chapter by chapter as I read it.

Two goals carry equal weight: a useful agent, and learning how agents are built with the tools the course uses.

- Vocabulary: [`GLOSSARY.md`](GLOSSARY.md)
- Decisions that need their reasons kept: [`docs/adr/`](docs/adr/)

## How we work

- Claude writes the code in small pieces and explains each one as we go. I read, question and run it.
- Ingestion goes **chapter by chapter, in my reading order**. A chapter enters the knowledge base only after my **review** of it.
- Every Part has a **custom** track (built by hand), a **done-for-you** track (MemoRizz) and an **advanced** track, as the course does.
- Each Part produces stage scripts that can be diffed against each other, plus one narrated notebook. Appbooks wait until Part 3.

## Settled choices

| Area | Choice |
|---|---|
| Repo | `harness_engineering_studies/architecture_agent/`, a private GitHub repo, separate from the course clone |
| Sources | Read from `../architecture-theory/` through a config path. PDFs, extracted text, passages, images and databases stay out of git |
| In git | Code, glossary, ADRs, `review/*.yaml`, and reviewed cards and concepts (paraphrased, short quotes) |
| Python | 3.12 with `uv`, one project with dependency groups: `custom`, `memorizz`, `metaharness` |
| Models | Sonnet 5.5 by default, Haiku 5.5 for routing (System One stand-in), Opus 5.5 for evaluation runs. Set in one config place |
| Reaching Claude | The API by default; the Claude Code CLI with `ARCH_AGENT_RESPONDER=cli` on a machine with no API key ([ADR 0003](docs/adr/0003-claude-cli-responder-where-there-is-no-api-key.md)) |
| Embeddings | all-MiniLM-L12-v2 throughout ([ADR 0002](docs/adr/0002-minilm-embeddings-with-small-to-big-retrieval.md)) |
| Storage | SQLite with a vector extension behind a backend interface, then Oracle AI Database 26ai at Stage 6 in its own container `arch-agent-oracle-26ai`, schema `ARCH_AGENT` ([ADR 0001](docs/adr/0001-sqlite-first-oracle-at-stage-6.md)) |
| OpenAI | A key is used in the MemoRizz tracks, so they behave as the course shows them |

## Stage 0: ingestion

Run with `uv run ingest <chapter> [--from-step N]`. Each step writes a file to `data/ingest/<chapter>/` that can be opened on its own.

| Step | Output | What it does |
|---|---|---|
| 1 Extract | `01_raw.txt` | Text of every page with pypdf |
| 2 Clean | `02_clean.txt` | Remove the browser's header and footer lines (date, title, URL, `n/73`), join words split across lines ("com- / ponent") |
| 3 Sections | `03_sections.json` | Section tree from the numbered headings (`P.3`, `2.4.1`). The further-reading section is dropped: from here on no step output holds it |
| 4 Figures | `04_figures.json`, `04_sections.json`, `images/` | Find captions by their bold label, including tables. Drop margin icons (by size and repetition). Give each caption the next picture in reading order, unless another caption or a heading comes first. Cut captions out of the section text |
| 5 Checklist and questions | `05_checklist.json`, `05_questions.json` | The summary checklist as one item, one entry per bullet (`checklist:ch02`). Each discussion question as its own item, numbered as in the chapter (`question:ch02:3`). Kept as they are, no model involved |
| 6 Passages | `06_passages.json` | Passages of at most 90 words (heading path included), split at sentence boundaries (a bullet starts a sentence), prefixed with the section's heading path, each pointing to its section (small-to-big). The checklist and discussion questions are items already, so they get no passages. A single sentence over 90 words stays whole and is flagged on the review page |
| 7 Structure | `07_viewtype_cards.json`, `07_cards.json`, `07_concepts.json`, `07_dropped_concepts.json` | Code finds a viewtype's five template sections (Ch 1 is one) and each style's six template subsections by position and title pattern. Claude fills the viewtype card and one style card per style through a JSON schema, via the model gateway (Sonnet 5.5; the tests use a scripted responder). **Every field carries a quote and the section it came from.** Claude also proposes the terms the chapter defines, in one call per chapter. Code keeps a concept only if its defining quote names the term (the rest go to the dropped file), merges a chapter's concepts that share a name or synonym, and gives a concept the name it already has in a chapter ingested before (`concept:view` everywhere) when the chapter uses that name too; another chapter's synonyms are never matched. The run prints the cost of its model calls |
| 8 Quote check | `08_checked_viewtype_cards.json`, `08_checked_cards.json`, `08_checked_concepts.json` | Code checks each quote (card fields and concept definitions) is in the section it cites, ignoring whitespace and the cleaner's hyphen joins. A field that fails is marked failed and kept. No model calls, so `--from-step 8` costs nothing |
| Review page (after every `ingest` and `review` run) | `data/review/<chapter>.md` | Rebuilt from the step files at the end of every run, whatever `--from-step` was. Section tree, counts, lines that look like headings but were kept as text, the checklist and the discussion questions, every card and concept with quotes and section numbers, the concepts dropped, every image beside its caption. Each item shows its review state; a *Needs a look* list comes first (items changed since my verdict, then pending items with a failed quote check, no picture, or a concept another chapter approved under the same id or as a synonym), and the page ends with my corrections and the chapter's review summary |

- My verdicts and corrections go in `review/<chapter>.yaml`, keyed by stable IDs taken from the book (`style:2.4`, `viewtype:module`, `fig:2.2`, `concept:view`), each stored with the item's content hash. I record them with `uv run review <chapter> approve|reject <id>...` and `uv run review <chapter> correct <id> <field> "<my wording>"`; `ingest` only reads the file, so a re-run keeps them.
- Each item is pending (no verdict), approved, corrected, rejected or changed (its content hash differs from the one stored with my verdict). Only approved and corrected items, with my corrections applied, reach the approved output: `data/approved/<chapter>.json` for later stages, and `review/<chapter>.approved.json` (cards and concepts only) to commit. Both are rebuilt by every `ingest` and `review` run.
- A concept another chapter already approved under the same id, or whose name is a synonym of a concept another chapter approved, shows that chapter's definition beside its own. Same meaning: I approve it. Different meaning (a homonym): I correct its `name`, and its approved id follows the new name (`concept:hedge` → `concept:field-hedge`); the review file keeps the pipeline's id.
- A synonym means its concept everywhere in the book, not only in the chapter that gave it. A word that means the concept only in one context goes in the definition, not in the synonyms: Ch 2's database view has the synonym "SQL view", not "view", which everywhere else is an architecture view. When a flag shows a synonym that is too broad, I correct the synonym in the chapter that gave it (`uv run review ch02 correct concept:database-view synonyms.0 "SQL view"`).
- Chapter order: **Ch 2** (to build the pipeline) → Ch 1 → Part I intro → Prologue → Ch 3–5 as I read them.
- Image descriptions are drafted by Claude and reviewed by me only when the evaluation shows a figure is needed.

## Part 1: study companion (read-only)

### Custom track

- [x] **Stage 0 · Ingest**: the pipeline above, Chapter 2 first
- [x] **Stage 1 · Single turn**: Claude answers DSA questions without the knowledge base, then with a whole chapter in the prompt, with tokens and cost printed. The **evaluation set** starts here: about 15 questions from the Ch 1–2 discussion questions plus my own, each with the sections that answer it
  - [x] The model answers alone, with the turn's trace and cost
  - [x] The whole chapter in the prompt (`uv run ask --chapter ch02`), refused until the chapter's review is done (#14)
  - [x] The evaluation set, `eval/questions.yaml`: 15 questions reviewed by me (#15)
  - [x] The evaluation runner and the citation score (`uv run evaluate stage_01`) (#16)
- [ ] **Stage 2 · Memory**: load approved items into SQLite with embeddings. Concepts with the same id from different chapters load as one concept that keeps each chapter's definition and sections. Semantic memory: passages and cards. Episodic memory: study sessions and questions. Procedural memory: how-to notes
- [ ] **Stage 3 · Semantic layer**: resolve a question to concepts and cards before searching; answers carry the sections they came from
- [ ] **Stage 4 · Skills**: *explain a style*, *compare two styles or views*, *quiz me on a chapter*, each loaded in full only when chosen, with the token savings shown
- [ ] **Stage 5 · Tools**: `search_passages`, `get_section`, `get_card`, `get_figure` (the image goes to Claude) behind an MCP server
- [ ] **Stage 6 · Complete harness**: LangGraph `recall → decide → write`, checkpoints, semantic cache, LangSmith traces, then the switch to Oracle 26ai (OracleSaver, in-database embeddings, Oracle Agent Memory)

Every stage is scored on the evaluation set against the stage before.

### Done-for-you track

- [ ] The same study companion on MemoRizz, using the same approved knowledge base

### Advanced track

- [ ] Ingestion rebuilt as a durable LangGraph workflow: `interrupt()` pauses for my chapter review and survives a crash
- [ ] Fair-evaluation capstone: custom build vs. MemoRizz build on the same evaluation set

## Part 2: acting on my repos (outline only)

Reads my repos and treats code and READMEs as untrusted. Writes documentation views behind approval gates. Haiku as System One routes requests. Scheduled quiz sessions (spaced repetition). Meta-harness: the same jobs on pi, Hermes and Claude Code, with the knowledge base served over MCP. Tavily and E2B come in here if they have a real job.

## Part 3: an agent that improves (outline only)

A cached prompt prefix with a cost per turn, a record of every turn, skills learned from documentation work I approved, the full **scorecard**. Advanced: add *Clean Architecture* and *A Philosophy of Software Design*, flag where the books disagree, and check every quote as the deep-research harness does.

## Open on purpose

- Part 2 and Part 3 details are designed when Part 1 is done.
- Chapters 3–5 are added as I read them.
