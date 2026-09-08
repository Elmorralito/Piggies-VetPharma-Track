#!/usr/bin/env python
"""
Demo runner for the token‑manager skill.
Usage: `python .agents/skills/token-manager/run_token_manager.py "User query" [--file PATH]`

The script simply forwards the arguments to :func:`utils.token_manager.prepare_prompt` and streams the response via
OpenAI's client.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

try:
    from openai import OpenAI  # type: ignore[import]
except Exception as exc:  # pragma: no cover
    raise RuntimeError("openai package required for demo script") from exc

# Import from project utils (relative to workspace root)
from utils.token_manager import count_tokens, prepare_prompt


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the token‑manager demo script")
    parser.add_argument("user_msg", help="User message sent to the model")
    parser.add_argument(
        "--file",
        type=Path,
        default=None,
        help="Optional path to a file whose contents will be chunked and added as context.",
    )
    args = parser.parse_args()

    payload: dict[str, list[dict]] = prepare_prompt(args.user_msg, args.file)
    token_estimate = sum(count_tokens(m["content"]) for m in payload["messages"])
    print(f"Prepared prompt – approx {token_estimate} tokens")

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Environment variable OPENAI_API_KEY is missing.")
    client = OpenAI(api_key=api_key)

    response = client.chat.completions.create(
        model="gpt-3.5-turbo",
        messages=payload["messages"],
        temperature=0.7,
        max_tokens=512,
    )

    print("\n=== Response ===")
    for choice in response.choices:
        print(choice.message.content)


if __name__ == "__main__":  # pragma: no cover
    main()
