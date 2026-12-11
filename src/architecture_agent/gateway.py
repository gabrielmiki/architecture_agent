"""The model gateway: the one door every model call goes through.

A step asks the gateway for JSON that follows a schema. The gateway passes
the request to a responder, prices the reply and records the call, so a run
can say what its model calls cost.

Three responders answer the same way:
- `AnthropicResponder` calls Claude through the Anthropic SDK (an API key).
- `ClaudeCliResponder`, the CLI responder, calls Claude through the Claude
  Code CLI, where there is no API key (ADR 0003).
- `ScriptedResponder` reads replies from a JSON file. The tests use it, so
  they run offline, cost nothing and give the same result every time.
"""

import json
import subprocess
import tempfile
from pathlib import Path
from typing import NamedTuple, Protocol

import anthropic

from architecture_agent import config


class GatewayError(Exception):
    """A model call that could not give the JSON it was asked for."""


class Request(NamedTuple):
    task: str  # what the call is for, such as "style:2.4"; scripts are keyed by it
    system: str
    prompt: str
    schema: dict  # the JSON schema the reply must follow


class Reply(NamedTuple):
    output: dict
    model: str  # the model that answered; it prices the call
    input_tokens: int
    output_tokens: int


class Responder(Protocol):
    def answer(self, model: str, request: Request) -> Reply: ...


class Call(NamedTuple):
    task: str
    model: str
    input_tokens: int
    output_tokens: int
    cost: float  # US dollars


def price(reply: Reply) -> float:
    if reply.model not in config.PRICES_PER_MILLION:
        raise GatewayError(f"No price for model {reply.model!r}: add it to config")
    input_price, output_price = config.PRICES_PER_MILLION[reply.model]
    return (reply.input_tokens * input_price + reply.output_tokens * output_price) / 1e6


class ModelGateway:
    def __init__(self, responder: Responder, model: str = config.DEFAULT_MODEL):
        self.responder = responder
        self.model = model
        self.calls: list[Call] = []

    def ask_json(self, request: Request) -> dict:
        """Ask for JSON that follows `request.schema`, and record what it cost."""
        reply = self.responder.answer(self.model, request)
        self.calls.append(
            Call(
                request.task,
                reply.model,
                reply.input_tokens,
                reply.output_tokens,
                price(reply),
            )
        )
        return reply.output

    def total_cost(self) -> float:
        return sum(call.cost for call in self.calls)

    def summary(self) -> str:
        """One line for the end of a run: "model calls: 1, $0.0054 (...)"."""
        tokens_in = sum(call.input_tokens for call in self.calls)
        tokens_out = sum(call.output_tokens for call in self.calls)
        return (
            f"model calls: {len(self.calls)}, ${self.total_cost():.4f} "
            f"({tokens_in} input tokens, {tokens_out} output tokens)"
        )


class ScriptedResponder:
    """Answers from a JSON file: {task: {"output", "input_tokens", "output_tokens"}}.

    A "*" entry, if present, answers every task the script does not name.
    """

    def __init__(self, script: Path):
        self.replies = json.loads(script.read_text())

    def answer(self, model: str, request: Request) -> Reply:
        scripted = self.replies.get(request.task, self.replies.get("*"))
        if scripted is None:
            raise GatewayError(f"The script has no reply for {request.task!r}")
        return Reply(
            scripted["output"], model, scripted["input_tokens"], scripted["output_tokens"]
        )


class AnthropicResponder:
    """Calls Claude with structured outputs, so the reply is JSON that follows
    the schema. The client is made on the first call: a run that asks
    nothing needs no credentials."""

    def __init__(self):
        self.client: anthropic.Anthropic | None = None

    def answer(self, model: str, request: Request) -> Reply:
        if self.client is None:
            self.client = anthropic.Anthropic()
        try:
            response = self.client.beta.messages.create(
                model=model,
                max_tokens=16000,
                system=request.system,
                messages=[{"role": "user", "content": request.prompt}],
                output_config={
                    "format": {"type": "json_schema", "schema": request.schema}
                },
                # If a safety classifier declines, the API re-runs the
                # request on a fallback model it picks; `response.model`
                # then names that model, which prices the call.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APIError as error:
            raise GatewayError(f"{request.task}: {error}") from error
        if response.stop_reason != "end_turn":
            raise GatewayError(f"{request.task}: stopped with {response.stop_reason}")
        text = next(block.text for block in response.content if block.type == "text")
        return Reply(
            json.loads(text),
            response.model,
            response.usage.input_tokens,
            response.usage.output_tokens,
        )


# Claude Code's own context is switched off: tools, MCP servers, skills and
# commands, settings files, and the saved session (see ADR 0003).
CLI_NO_CONTEXT_FLAGS = [
    "--tools", "",
    "--strict-mcp-config",
    "--disable-slash-commands",
    "--setting-sources", "",
    "--no-session-persistence",
]

# A chapter's concepts call is the longest; ten minutes is far more than it needs.
CLI_TIMEOUT_SECONDS = 600


class ClaudeCliResponder:
    """The CLI responder: runs `claude -p` with the request's JSON schema and
    reads the reply from the CLI's one JSON result: `structured_output` is
    the reply, `usage` gives the tokens. `command` is the CLI to run; the
    tests pass a stand-in."""

    def __init__(self, command: str = "claude"):
        self.command = command

    def answer(self, model: str, request: Request) -> Reply:
        arguments = [
            self.command, "-p",
            "--model", model,
            "--system-prompt", request.system,
            "--json-schema", json.dumps(request.schema),
            "--output-format", "json",
            *CLI_NO_CONTEXT_FLAGS,
        ]
        # The prompt goes in on stdin: a whole chapter is too long for an
        # argument. The CLI runs in an empty folder, so it finds no
        # CLAUDE.md to add to the prompt.
        with tempfile.TemporaryDirectory() as empty_folder:
            try:
                completed = subprocess.run(
                    arguments,
                    input=request.prompt,
                    capture_output=True,
                    text=True,
                    cwd=empty_folder,
                    timeout=CLI_TIMEOUT_SECONDS,
                )
            except FileNotFoundError as error:
                raise GatewayError(
                    f"{request.task}: no {self.command!r} command. Is Claude Code installed?"
                ) from error
            except subprocess.TimeoutExpired as error:
                raise GatewayError(
                    f"{request.task}: no answer in {CLI_TIMEOUT_SECONDS} seconds"
                ) from error
        try:
            result = json.loads(completed.stdout)
        except json.JSONDecodeError as error:
            said = (completed.stdout + completed.stderr).strip()[:500]
            raise GatewayError(f"{request.task}: the CLI did not answer JSON: {said}") from error
        # Success is the result's `subtype`, not its `stop_reason`: a
        # structured reply can end with "tool_use" and still be complete.
        if result.get("is_error") or result.get("subtype") != "success":
            raise GatewayError(
                f"{request.task}: {result.get('subtype')}: {result.get('result')}"
            )
        output = result.get("structured_output")
        if not isinstance(output, dict):
            raise GatewayError(f"{request.task}: the CLI gave no structured output")
        usage = result.get("usage", {})
        if "input_tokens" not in usage or "output_tokens" not in usage:
            raise GatewayError(f"{request.task}: the CLI gave no token usage")
        # Tokens written to or read from the CLI's prompt cache are input too,
        # priced at the full input price (see ADR 0003).
        input_tokens = (
            usage["input_tokens"]
            + usage.get("cache_creation_input_tokens", 0)
            + usage.get("cache_read_input_tokens", 0)
        )
        return Reply(
            output, self._answering_model(model, result), input_tokens, usage["output_tokens"]
        )

    @staticmethod
    def _answering_model(asked: str, result: dict) -> str:
        """The model that answered, from the CLI's per-model usage: the one
        asked for if it is there; otherwise the one that wrote the most (a
        fallback; a small helper model may be listed beside it)."""
        used = result.get("modelUsage", {})
        if asked in used or not used:
            return asked
        return max(used, key=lambda name: used[name].get("outputTokens", 0))


# The ways to reach Claude, by the name ARCH_AGENT_RESPONDER gives them.
RESPONDERS: dict[str, type[AnthropicResponder] | type[ClaudeCliResponder]] = {
    "api": AnthropicResponder,
    "cli": ClaudeCliResponder,
}


def gateway_from_environment() -> ModelGateway:
    """The scripted responder when ARCH_AGENT_SCRIPT is set (the tests);
    otherwise the responder ARCH_AGENT_RESPONDER names."""
    script = config.script_path()
    if script:
        return ModelGateway(ScriptedResponder(script))
    name = config.responder_name()
    if name not in RESPONDERS:
        raise SystemExit(
            f"ARCH_AGENT_RESPONDER must be one of {', '.join(RESPONDERS)}, not {name!r}"
        )
    return ModelGateway(RESPONDERS[name]())
