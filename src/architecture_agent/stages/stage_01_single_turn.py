"""Stage 1, single turn: the model answers alone, with no knowledge base.

This is the baseline every later stage is measured against. The model has no
part of the book in front of it, so it cannot cite the book's sections.

    uv run ask "What is a viewtype?"
"""

import argparse

from architecture_agent.answer import Answer, model_span, print_answer
from architecture_agent.gateway import (
    GatewayError,
    ModelGateway,
    Request,
    gateway_from_environment,
)

SYSTEM = (
    "You help the owner study the book Documenting Software Architectures: "
    "Views and Beyond. Answer from what you know of software architecture, "
    "clearly and briefly. You have no part of the book in front of you, so "
    "you cannot cite its sections: leave cited_sections empty."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "cited_sections": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answer", "cited_sections"],
    "additionalProperties": False,
}


def ask(question: str, gateway: ModelGateway) -> Answer:
    calls_before = len(gateway.calls)
    output = gateway.ask_json(Request("ask", SYSTEM, question, SCHEMA))
    turn_calls = gateway.calls[calls_before:]
    # Only a section the model was shown can be cited. This stage shows it
    # none, so any id it names is made up and dropped.
    shown_sections: set[str] = set()
    return Answer(
        text=output["answer"],
        cited_sections=[s for s in output["cited_sections"] if s in shown_sections],
        recalled=[],
        trace=[model_span(call) for call in turn_calls],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the model alone (Stage 1).")
    parser.add_argument("question")
    args = parser.parse_args()

    gateway = gateway_from_environment()
    try:
        answer = ask(args.question, gateway)
    except GatewayError as error:
        # Calls made before the error were still paid for: say so.
        print(gateway.summary())
        raise SystemExit(f"ask: {error}")
    print_answer(answer)
    print(gateway.summary())
