# The CLI responder: Claude through Claude Code where there is no API key

The owner also works on a machine where no Anthropic API key can be had, but where Claude Code is installed and logged in. A third responder, the CLI responder (`ClaudeCliResponder`), reaches Claude there by running `claude -p` with the request's system prompt and JSON schema (`--json-schema`), the prompt on stdin, and Claude Code's own context switched off (no tools, MCP servers, skills, settings or saved session; it runs in an empty folder so no `CLAUDE.md` is read). `ARCH_AGENT_RESPONDER=cli` picks it; the API stays the default, and a test script (`ARCH_AGENT_SCRIPT`) wins over both, so a test can never make a real call. It slots in behind the model gateway, so no step changes.

The gateway still prices CLI calls from the price table. On a subscription nothing is billed per call, but the figure shows how large each call is, and cached input is counted at the full input price, so it errs high.

## Considered options

- **Extract the Claude Code login token and pass it to the Anthropic SDK**: no new responder, but it uses a credential outside the client it was issued to, which is not a supported use.
- **Claude on Bedrock or Vertex**: a supported key, and a small change to `AnthropicResponder`, but only where the employer offers it.
- **Another provider's key**: needs a different structured-output path and model, so ingestion would no longer be the same pipeline on both machines.
- **Leave the context on**: simpler flags, but each call would carry about 124K tokens of Claude Code's own context instead of about 1K.
