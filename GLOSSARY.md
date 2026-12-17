# Architecture Agent

An agent that helps its owner study software architecture and apply it to their projects. Its knowledge comes from architecture books, and it is built by following the progression of the Harness Engineering for AI Agents course.

The books' own vocabulary (view, style, element, relation…) is the agent's *content* and lives in the knowledge base. This glossary holds only the project's language.

## Knowledge

**Source**:
One book in the knowledge base.
_Avoid_: document, file

**Chapter**:
One part of a source that is ingested and reviewed on its own, named by a short id such as `ch02`, `part1` or `prologue`. Each chapter is one PDF.
_Avoid_: document, file

**Section**:
A numbered unit of a source, such as `2.4.1`. It is the smallest thing a citation points to.

**Passage**:
A retrievable piece of text inside one section, labelled with the path of its section.
_Avoid_: chunk, document, fragment

**Concept**:
One entry of the agreed vocabulary, with a definition and the sections that define it.
_Avoid_: term, keyword

**Style card**:
A structured summary of one architecture style, following the source's own template for describing styles.
_Avoid_: style note, summary

**Figure**:
A numbered illustration or table of a source (`fig:2.4`, `table:2.1`), held as its caption, the section it belongs to, the sections that mention it, and optionally its image and a written description.
_Avoid_: figure stub, image, diagram

**Viewtype card**:
A structured summary of one viewtype (module, component-and-connector or allocation). Every style card belongs to exactly one viewtype card.
_Avoid_: view card

**Knowledge base**:
Everything the agent knows from its sources: sources, sections, passages, concepts, style cards and viewtype cards.
_Avoid_: corpus, evidence library, KB

**Note**:
A short how-to the owner writes in their own words about how the agent should work, such as "when comparing two styles, start with their relations". One Markdown file in `notes/`, committed; no book text. At Stage 2 every note goes in the prompt.
_Avoid_: instruction, rule, skill

**Skill**:
A short Markdown file in `skills/` that tells the model how to do one job, such as explaining a style from its card. Its first line is its description; the rest is its text. Every turn the model sees only each skill's name and description (the catalog) and chooses one or none; the full text of the chosen skill alone is loaded. From Stage 4. The quiz skill is kept apart in `skills/quiz/`: it is not in the catalog and is loaded only by the `quiz` command.
_Avoid_: tool, prompt, plugin

**Quiz**:
The `quiz` command: the owner is asked a chapter's discussion questions one at a time and each answer is marked against the question's key points, naming what it got and missed and, when weak, the sections to reread. The marking is done under the quiz skill.
_Avoid_: test, exam

**Review**:
The owner's check of what was extracted from one chapter against the chapter itself. Only items the owner approved, with their corrections, enter the knowledge base.
_Avoid_: validation, approval

**Verdict**:
The owner's judgement of one item in a review: approved, rejected or corrected. It is stored with the item's content hash, so a later change to the item turns it back into something to check.
_Avoid_: status, decision

**Review state**:
Where one item stands in its chapter's review: pending (no verdict yet), approved, corrected, rejected, or changed (its content differs from what the verdict judged, so it needs another look).
_Avoid_: status

**Correction**:
The owner's wording for one text field of an item, which replaces the extracted wording in the approved output. The step files keep the model's words.
_Avoid_: edit, fix

**Approved output**:
The items whose verdict is approved or corrected and that have not changed since, with corrections applied. It is the only thing later stages read from a chapter.
_Avoid_: reviewed data, final output

**Checklist**:
The summary checklist that closes a chapter of a source, kept as rules for reviewing documentation.

**Discussion question**:
A question from the end of a chapter of a source, used to quiz the owner and to seed the scorecard.

## Answering

**Turn**:
One question from the owner and the agent's answer to it.
_Avoid_: request, exchange

**Answer**:
What every stage gives back for a turn: the text, the sections it cites, the items recalled for it and its trace.
_Avoid_: response, reply

**Session**:
A named run of study that the owner continues across questions (`ask --session layers`). Its turns are saved, so a later turn can build on the earlier ones. Without a name, a turn is not remembered.
_Avoid_: conversation, thread

**Context card**:
What the model sees of a session for one turn. At Stage 2 it is the session's last 3 turns, word for word; later stages add a summary and relevant memories behind the same function.
_Avoid_: history, memory

**Recalled**:
The sections a search brought in front of the model for a turn: the whole section of each matching passage, each once. Not the evaluation's recall, which is the share of expected sections that were cited.
_Avoid_: retrieved, fetched

**Resolve**:
To find the concepts and cards a question names, before searching. A concept is named by its canonical name or a synonym; a style or viewtype card by its name, or its name without the last word ("layered" names the Layered Style). The sections that define the concepts are recalled first (up to a set number), then each card with all of its sections, then the search adds its own. From Stage 3.
_Avoid_: lookup, tag

**Trace**:
The list of steps the harness took for one turn, in order, so the owner can see how an answer was made.
_Avoid_: log

**Span**:
One step in a trace, such as a model call, or a citation dropped because it names a section the model was not shown; a recall span (from Stage 2) lists the sections recalled and their scores; later stages add tool and cache spans. A skill span (from Stage 4) says which skill was chosen and the tokens that saved.

## Measurement

**Evaluation set**:
A small set of questions, each with the sections that hold its answer, used to score every stage against the one before. A stage's score is the average, over the questions, of recall (the share of expected sections it cited) and precision (the share of cited sections that were expected).
_Avoid_: test set, benchmark

**Scorecard**:
The agent's claims stated as checks with pass marks, giving a READY or BLOCKED verdict.

## Build

**Part**:
A step up in what the agent can do, mirroring one part of the course.

**Track**:
One way of building the agent within a part: custom, done-for-you or advanced.

**Stage**:
One runnable step of a track that adds a single harness layer.

**Model gateway**:
The one door every model call goes through. It prices each call, so a run can say what it cost.
_Avoid_: client, LLM wrapper

**Scripted responder**:
The stand-in for the model in tests: it answers from a file of replies, offline and the same every time.
_Avoid_: mock model, fake LLM

**CLI responder**:
The responder that reaches Claude through the Claude Code CLI and the owner's Claude login, on a machine with no API key. `ARCH_AGENT_RESPONDER=cli` picks it.
_Avoid_: CLI backend, Claude Code mode

**Quote check**:
Code's check that a quote on a card appears in the section the card says it came from.
_Avoid_: validation, verification
