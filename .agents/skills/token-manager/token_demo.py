"""
Demo script showing how to use the :pyfunc:`utils.token_manager.prepare_prompt`
utility together with the official ``openai`` Python client.

Prerequisites
--------------
* Install the required packages (``tiktoken`` and ``openai``).  In a
  poetry environment you can add them with:

    poetry add tiktoken openai

* Set an OpenAI API key in your environment.  For example::

      export OPENAI_API_KEY="sk-..."

Usage
------
Running this file will send a short user question together with the
contents of ``modules/api/src/papita_txnsapi/__init__.py`` (if it exists)
to the model and print the response.

Example::

    python examples/token_demo.py "Explain the purpose of this module"
"""

from __future__ import annotations

import argparse
import pathlib
import os
from typing import Any, Dict

try:
    from openai import OpenAI  # type: ignore[import]
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "The 'openai' package is required for token_demo.py. Install with `pip install openai`."
    ) from exc

from utils.token_manager import prepare_prompt, count_tokens


def main() -> None:
    parser = argparse.ArgumentParser(description="Demo OpenAI prompt using token manager")
    parser.add_argument("user_message", help="The user message to send to the model")
    parser.add_argument(
        "--file",
        type=pathlib.Path,
        default=None,
        help="Optional path to a file whose contents will be chunked and sent as context.",
    )
    args = parser.parse_args()

    # Prepare the message payload
    payload: Dict[str, Any] = prepare_prompt(args.user_message, args.file)
    total_tokens = sum(count_tokens(msg["content"]) for msg in payload["messages"])
    print(f"Prepared prompt with {total_tokens} tokens (approx.)")

    # Create the client and request a completion
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY environment variable is missing")
    client = OpenAI(api_key=api_key)

    response = client.chat.completions.create(
        model="gpt-3.5-turbo",  # or gpt-4 if you have access
        messages=payload["messages"],
        temperature=0.7,
        max_tokens=512,
    )

    print("\nResponse:\n")
    for choice in response.choices:
        print(choice.message.content)


if __name__ == "__main__":  # pragma: no cover
    main()