# Stage 4 tickets: skills

Parent: #2 (stories 19 to 23). Source mode: direct. Sources: the Stage 4 line in `PLAN.md`, stories 19 to 23 of the spec, the Stage 3 result (recall 0.71, precision 0.56), and `docs/stage-3-tickets.md` for the format.

Stories:

- 19: an *explain a style* skill, a structured explanation that follows the style card
- 20: a *compare two styles or views* skill, differences and relations side by side
- 21: a *quiz me on a chapter* skill built from the discussion questions
- 22: the quiz says which sections to reread when an answer is bad
- 23: a skill's full text is loaded only when it is chosen, with the token savings shown

Intent: the agent gets named jobs. Today every turn is answered the same way. A skill is a short Markdown file that tells the model how to do one job (which card fields to follow, how to lay out a comparison, how to grade an answer). Only each skill's name and one-line description are always in the prompt; the full text is loaded when the skill is chosen, and the run shows what that saved. This is the course's progressive disclosure.

Order: T1 → T2 → T3 → T4. T1 can start now. T2 and T3 both need only T1, so they can go in either order.

Decided:

- A skill is one Markdown file in `skills/`, committed (our own wording, no book text), like the notes in `notes/`. Its first line is the description.
- A new Stage 4 (`stage_04_skills.py`), readable as a diff of `stage_03_semantic_layer.py`, as every stage is.
- A skill is chosen by the model from the catalog (names and descriptions). The default is no skill, so a question that fits none is answered exactly as in Stage 3.

---

## T1: Skills: the mechanism, and *explain a style*

Label: `ready-for-agent`. Parent: #2 (stories 19, 23). Blocked by: none.

### What to build

Stage 4 reads the skills in `skills/` through the backend or a loader (the same pattern as notes). The prompt carries only the catalog, one line per skill. A first model call chooses a skill or none (a `skill` span in the trace). If one is chosen, its full text goes into the prompt of the answering call. The trace and the run's output show the tokens: what the catalog costs, what the chosen skill adds, and what loading every skill in full would have cost.

The first skill is *explain a style*. For a question that names a style, the explanation follows the style card's fields in order (elements, relations, properties, purpose, notations, relation to other styles), each point tied to the section it came from. The card comes from Stage 3's resolving, which is unchanged.

Deferred: the other two skills (T2, T3), scoring (T4), choosing with the cheap model (Haiku) instead of the answering model.

### Acceptance criteria

- [ ] Skills are loaded from `skills/` and only their name and description are in the prompt until one is chosen
- [ ] The model's choice is a `skill` span in the trace; no skill chosen means the turn is the same as in Stage 3
- [ ] A chosen skill's full text is in the answering call's prompt
- [ ] The run shows the tokens saved against loading every skill in full
- [ ] "Explain the layered style" produces an explanation that follows the style card's fields, citing their sections
- [ ] Only a shown section can be cited, as before
- [ ] `ask` uses Stage 4 as the newest stage and `evaluate stage_04` works

---

## T2: Skills: *compare two styles or views*

Label: `ready-for-agent`. Parent: #2 (story 20). Blocked by: T1.

### What to build

A second skill file. A question that names two styles or two views is answered side by side: what they share, how they differ, how they relate (each card's "relation to other styles"). Each side keeps its own label, definition and sections, as in Stage 3. The skill is chosen from the catalog like any other.

Deferred: comparing more than two things; the quiz (T3).

### Acceptance criteria

- [ ] A question naming two styles loads the compare skill and nothing else
- [ ] The answer's sections for each side are shown and citable
- [ ] The skill's text is loaded only for such a question, and the trace shows it
- [ ] One real run is read by the owner, who confirms the book's differences are kept

---

## T3: Skills: *quiz me on a chapter*

Label: `ready-for-agent`. Parent: #2 (stories 21, 22). Blocked by: T1.

### What to build

A `quiz` command: `uv run quiz ch02`. It asks one of the chapter's discussion questions (read through the backend), waits for the owner's answer at the prompt, then marks it against the question's key points and says which sections to reread when the answer is weak. The quiz skill's text is loaded only for this job. The questions' key points and sections come from `eval/questions.yaml` where a question has them; for another question the model marks against the sections it was shown.

Deferred: spaced repetition (Part 2); a score kept across quizzes; chapters without reviewed questions.

### Acceptance criteria

- [ ] The command asks the chapter's discussion questions one at a time and reads the owner's answer
- [ ] The marking names the key points the answer got and missed
- [ ] A weak answer ends with the sections to reread, by number
- [ ] A chapter that is not loaded, or has no questions, says so plainly and exits
- [ ] The quiz skill's text is not in any other turn's prompt

---

## T4: Score Stage 4 against Stage 3

Label: `ready-for-human`. Parent: #2 (story 23). Blocked by: T2, T3.

### What to build

The owner runs `ARCH_AGENT_RESPONDER=cli uv run evaluate stage_04` with the real model (it costs money, and each turn now makes two calls). The table is compared with Stage 3 (0.71 / 0.56), Stage 2 (0.47 / 0.51) and Stage 1 (0.82 / 0.40) in a comment, with the token savings the runs showed and an explanation of any question that got worse. Any fix becomes its own issue.

### Acceptance criteria

- [ ] The evaluation runs and saves `data/evaluation/stage_04.json`
- [ ] A comment shows the four-stage table and the token savings
- [ ] The comment says which questions changed and why
- [ ] `PLAN.md` Stage 4 is ticked

---

## Performed checks

- Each ticket crosses the layers it needs (skill file, loader, prompt, trace, command) and has a completion check.
- T1 is the tracer bullet: the whole mechanism plus one skill. T2 and T3 each add one skill on top of it and are independent of each other.
- Stage 3's follow-up issues (longest matching name, match by meaning, `RECALL_PASSAGES`) are not blockers: Stage 4 runs on the Stage 3 resolving as it is.

## Assumptions and open questions

- The model chooses a skill with one extra call. That is a second call on every turn. The cheap model (Haiku) could do it; T1 uses the answering model and the choice stays in one function so it can change.
- The quiz's key points and sections come from `eval/questions.yaml`, which covers only Chapters 1 and 2. Other chapters fall back to the shown sections.
- Section numbers of the quiz questions use the questions' ids (`question:ch02:3`).
- Whether the compare skill should also work for two concepts (not just styles and views) is left out of T2.

## Limitations

GitHub is not reachable from the development machine, so these live here. Create the issues from this file with the labels shown, `Parent: #2` and a "Blocked by" line.

## Next route

Review. Then `/mattpocock-skills:implement T1` (Stage 4 tickets), or edit this file first.
