"""Skill-local re-export of the project token manager helpers."""

from utils.token_manager import (
    chunk_file,
    count_tokens,
    load_system_prompt,
    prepare_prompt,
    summarize_text,
)

__all__ = [
    "chunk_file",
    "count_tokens",
    "load_system_prompt",
    "prepare_prompt",
    "summarize_text",
]

if __name__ == "__main__":  # pragma: no cover
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Token manager demo")
    parser.add_argument("user", help="User message to tokenise")
    parser.add_argument("--file", type=Path, default=None, help="Optional file to chunk")
    args = parser.parse_args()

    payload = prepare_prompt(args.user, args.file)
    print(payload["messages"][-1]["content"][:200])
    print("\nTotal tokens:", sum(count_tokens(m["content"]) for m in payload["messages"]))
