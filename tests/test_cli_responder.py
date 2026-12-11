"""The CLI responder, against a stand-in `claude` command
(tests/stand_in_claude.py).

The stand-in records the arguments and stdin it was given and prints a
reply shaped like the real CLI's, so the tests run offline and cost nothing.
"""

import json
from pathlib import Path

import pytest

from architecture_agent.gateway import (
    AnthropicResponder,
    ClaudeCliResponder,
    GatewayError,
    Request,
    ScriptedResponder,
    gateway_from_environment,
)

STAND_IN = Path(__file__).parent / "stand_in_claude.py"

REQUEST = Request(
    task="ask",
    system="Answer briefly.",
    prompt="What is a viewtype?",
    schema={"type": "object", "properties": {"answer": {"type": "string"}}},
)

# The parts of the real CLI's reply the responder reads.
SUCCESS = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "stop_reason": "tool_use",  # what a complete structured reply can end with
    "structured_output": {"answer": "A kind of view."},
    "usage": {
        "input_tokens": 10,
        "cache_creation_input_tokens": 1000,
        "cache_read_input_tokens": 90,
        "output_tokens": 50,
    },
    "modelUsage": {"claude-sonnet-5-5": {"outputTokens": 50}},
}


@pytest.fixture
def stand_in(tmp_path, monkeypatch):
    """Ask the stand-in with a given reply; returns the reply and the call
    the stand-in saw."""

    def ask(reply: str):
        (tmp_path / "reply").write_text(reply)
        monkeypatch.setenv("STAND_IN_REPLY", str(tmp_path / "reply"))
        monkeypatch.setenv("STAND_IN_RECORD", str(tmp_path / "call.json"))
        answer = ClaudeCliResponder(str(STAND_IN)).answer("claude-sonnet-5-5", REQUEST)
        return answer, json.loads((tmp_path / "call.json").read_text())

    return ask


def test_answers_with_the_structured_output_and_its_tokens(stand_in):
    reply, _ = stand_in(json.dumps(SUCCESS))

    assert reply.output == {"answer": "A kind of view."}
    assert reply.model == "claude-sonnet-5-5"
    assert reply.input_tokens == 10 + 1000 + 90  # cached tokens are input too
    assert reply.output_tokens == 50


def test_sends_the_request_and_switches_off_claude_codes_own_context(stand_in):
    _, call = stand_in(json.dumps(SUCCESS))

    args = call["args"]

    def value_of(flag: str) -> str:
        return args[args.index(flag) + 1]

    assert call["stdin"] == "What is a viewtype?"  # the prompt goes in on stdin
    assert value_of("--model") == "claude-sonnet-5-5"
    assert value_of("--system-prompt") == "Answer briefly."
    assert json.loads(value_of("--json-schema")) == REQUEST.schema
    assert value_of("--output-format") == "json"
    assert value_of("--tools") == ""
    assert value_of("--setting-sources") == ""
    assert "--strict-mcp-config" in args
    assert "--disable-slash-commands" in args
    assert "--no-session-persistence" in args
    assert "--bare" not in args  # it would refuse the owner's login
    # It runs away from the repo, so no CLAUDE.md joins the prompt.
    assert not Path(call["cwd"]).resolve().is_relative_to(Path.cwd().resolve())


@pytest.mark.parametrize(
    "model_usage, priced_as",
    [
        ({"claude-sonnet-5": {"outputTokens": 50}}, "claude-sonnet-5"),  # a fallback
        (  # a small helper model listed beside the one that answered
            {"claude-haiku-5-5": {"outputTokens": 3}, "claude-sonnet-5-5": {"outputTokens": 50}},
            "claude-sonnet-5-5",
        ),
        (  # a fallback with a helper beside it: the one that wrote the most
            {"claude-haiku-5-5": {"outputTokens": 3}, "claude-sonnet-5": {"outputTokens": 50}},
            "claude-sonnet-5",
        ),
    ],
)
def test_the_model_that_answered_prices_the_call(stand_in, model_usage, priced_as):
    reply, _ = stand_in(json.dumps({**SUCCESS, "modelUsage": model_usage}))

    assert reply.model == priced_as


@pytest.mark.parametrize(
    "reply, message",
    [
        (json.dumps({**SUCCESS, "is_error": True, "subtype": "error_during_execution"}), "error_during_execution"),
        (json.dumps({**SUCCESS, "subtype": "error_max_turns"}), "error_max_turns"),
        (json.dumps({k: v for k, v in SUCCESS.items() if k != "structured_output"}), "no structured output"),
        (json.dumps({k: v for k, v in SUCCESS.items() if k != "usage"}), "no token usage"),
        ("Not logged in", "did not answer JSON: Not logged in"),  # why is on stdout
    ],
)
def test_a_failed_call_is_a_gateway_error(stand_in, reply, message):
    with pytest.raises(GatewayError, match=message):
        stand_in(reply)


def test_a_missing_cli_is_a_gateway_error(tmp_path):
    with pytest.raises(GatewayError, match="Is Claude Code installed"):
        ClaudeCliResponder(str(tmp_path / "no-such-claude")).answer("claude-sonnet-5-5", REQUEST)


# Which responder a run uses, from the environment.


def responder_of_environment(monkeypatch, **env):
    for name in ("ARCH_AGENT_SCRIPT", "ARCH_AGENT_RESPONDER"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return gateway_from_environment().responder


def test_the_api_is_the_default(monkeypatch):
    assert isinstance(responder_of_environment(monkeypatch), AnthropicResponder)


def test_cli_picks_the_cli_responder(monkeypatch):
    responder = responder_of_environment(monkeypatch, ARCH_AGENT_RESPONDER="cli")
    assert isinstance(responder, ClaudeCliResponder)


def test_a_script_wins_over_the_responder_setting(monkeypatch, tmp_path):
    # The tests set a script: they must never reach the real CLI or API.
    script = tmp_path / "script.json"
    script.write_text("{}")
    responder = responder_of_environment(
        monkeypatch, ARCH_AGENT_SCRIPT=str(script), ARCH_AGENT_RESPONDER="cli"
    )
    assert isinstance(responder, ScriptedResponder)


def test_an_unknown_responder_stops_the_run(monkeypatch):
    with pytest.raises(SystemExit, match="must be one of api, cli, not 'cli '"):
        responder_of_environment(monkeypatch, ARCH_AGENT_RESPONDER="cli ")
