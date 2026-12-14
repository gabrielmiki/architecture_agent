"""What every stage of the agent gives back for a question.

All stages share one entry point, `ask(question, session) -> Answer` in the
spec, so the evaluation can score any stage the same way. Stage 1 has no
memory, so its `ask` takes the model gateway and no session; the session
joins at Stage 2, with episodic memory. Later stages fill in more of the
answer: Stage 1 recalls nothing, and its trace holds only the model call.
"""

from typing import NamedTuple

from architecture_agent.gateway import Call


class Span(NamedTuple):
    """One step the harness took for a turn: "model" for now; "recall",
    "tool" and "cache" come with later stages."""

    kind: str
    detail: str


class Answer(NamedTuple):
    text: str
    cited_sections: list[str]  # section ids, such as "section:2.4.1"
    recalled: list[str]  # ids of the items put in front of the model
    trace: list[Span]


def model_span(call: Call) -> Span:
    return Span(
        "model",
        f"{call.model}: {call.input_tokens} input tokens, "
        f"{call.output_tokens} output tokens, ${call.cost:.4f}",
    )


def keep_shown(named: list[str], shown: set[str]) -> tuple[list[str], list[Span]]:
    """The cited sections the model was shown, and a span for each it made up.
    Only a section it was shown can be cited."""
    kept = [s for s in named if s in shown]
    dropped = [Span("dropped", f"{s} is not a section it was shown") for s in named if s not in shown]
    return kept, dropped


def print_answer(answer: Answer) -> None:
    """The answer, its citations and its trace, as the `ask` command shows them."""
    print(answer.text)
    print()
    print(f"cited sections: {', '.join(answer.cited_sections) or 'none'}")
    print("trace:")
    for span in answer.trace:
        print(f"  {span.kind} {span.detail}")
