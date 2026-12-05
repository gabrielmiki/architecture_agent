# SQLite first, Oracle AI Database 26ai swapped in at Stage 6

Part 1 Stages 0–5 store the knowledge base and memory in SQLite with a vector extension, behind a backend interface. Stage 6 swaps in Oracle AI Database 26ai (OracleSaver, in-database embeddings, Oracle Agent Memory) in its own container (`arch-agent-oracle-26ai`, schema `ARCH_AGENT`). This mirrors the course, whose appbooks run on a local SQLite mirror and whose live path is Oracle. Each harness layer is learned without Docker in the way, Oracle is still learned because every later Part depends on it, and the backend interface is what makes the swap a one-line change.

## Considered options

- **Oracle from Stage 0**: matches the live course stack, but every early stage carries a 2 GB container and its setup.
- **SQLite only**: lighter, but drifts from the course from Part 2 onward, where Oracle Agent Memory and OracleSaver are part of the lesson.
- **Reuse the course's `ppa-custom-oracle-26ai` container**: one container fewer, but it ties this project to the course's data and lifecycle.
