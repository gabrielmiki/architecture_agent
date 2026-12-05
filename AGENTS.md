# Architecture Agent

An agent that helps its owner study software architecture and apply it to their
projects, built by following the Harness Engineering for AI Agents course.
See `PLAN.md` for the plan and its progress.

## Project rules

- The sources are copyrighted books. Never commit their text, images or anything
  generated from them: PDFs, `data/`, passages and databases stay out of git.
  Reviewed cards and concepts (paraphrased, with short quotes) may be committed.
- Code is written in small pieces, each explained to the owner before moving on.
  The owner learns from the code, so prefer clear over clever.
- Only approved items from `review/*.yaml` enter the knowledge base.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues on `gabrielmiki/architecture_agent`, through the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
