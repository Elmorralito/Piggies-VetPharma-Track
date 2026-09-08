# token_manager.py
"""
Utility helpers for token counting and lightweight summarization.
This module is designed to keep the LLM prompt size within a specified budget while still providing enough context for the model.
"""
import os
from pathlib import Path
from functools import lru_cache

try:
    # tiktoken implements the same BPE as OpenAI models and is very fast.
    import tiktoken
except ImportError:  # pragma: no cover
    raise RuntimeError(
        "tiktoken not installed. Install with `pip install tiktoken` or add to poetry"
    )

# A single, reusable system prompt – keep it short and change only when necessary.
_SYSTEM_PROMPT = (
    "You are a helpful assistant. Keep answers short and precise."
)


def load_system_prompt() -> str:
    """Return the cached system prompt."""
    return _SYSTEM_PROMPT

# Token counting – cached for speed.
@lru_cache(maxsize=1024)
def count_tokens(text: str) -> int:
    """Return the number of tokens in *text* using tiktoken.
    The encoding used matches the GPT‑3.5 Turbo model; change if you use a different model.
    """
    encoding = tiktoken.encoding_for_model("gpt-3.5-turbo")
    return len(encoding.encode(text))

# Very lightweight summarizer – fallback when no external summarization lib is available.
def summarize_text(raw: str, max_words: int = 400) -> str:
    """Return a trimmed version of *raw* limited to *max_words* words.
    If the input is already short, it is returned unchanged.
    """
    words = raw.split()
    if len(words) <= max_words:
        return raw
    return " ".join(words[:max_words]) + " …"

# Token‑aware chunker for large files (e.g., README, changelog).
def chunk_file(path: Path, target_tokens: int = 2000) -> list[str]:
    """Split *path* into chunks that consume roughly *target_tokens* tokens.

    The function reads the file once, splits on whitespace, and groups words until adding another word would exceed the token budget.
    Each chunk is a string ready to be sent as an assistant message.
    """
    content = path.read_text(encoding="utf-8")
    words = content.split()
    chunks: list[str] = []
    current: list[str] = []

    for w in words:
        test = " ".join(current + [w])
        if count_tokens(test) > target_tokens and current:
            chunks.append(" ".join(current))
            current = [w]
        else:
            current.append(w)

    if current:
        chunks.append(" ".join(current))
    return chunks

# Example integration – prepare a prompt payload for the OpenAI client.
def prepare_prompt(user_msg: str, file_path: Path | None = None) -> dict[str, list[dict]]:
    """Return a dictionary compatible with `client.chat.completions.create()`.

    The function builds a message list consisting of a single system message, the user message and, if *file_path* is provided and exists, assistant messages containing token‑aware chunks of that file.
    """
    system_msg = load_system_prompt()
    cleaned_user = user_msg.strip()

    assistant_msgs: list[dict] = []
    if file_path and file_path.exists():
        for chunk in chunk_file(file_path):
            assistant_msgs.append({"role": "assistant", "content": chunk})

    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": cleaned_user},
    ] + assistant_msgs

    return {"messages": messages}

# If this module is run directly, perform a quick demo.
if __name__ == "__main__":  # pragma: no cover
    import argparse
    parser = argparse.ArgumentParser(description="Token manager demo")
    parser.add_argument("user", help="User message to tokenise")
    parser.add_argument("--file", type=Path, default=None, help="Optional file to chunk")
    args = parser.parse_args()

    payload = prepare_prompt(args.user, args.file)
    print(payload["messages"][-1]["content"][:200])  # show a preview of the last chunk
    print("\nTotal tokens:", sum(count_tokens(m["content"]) for m in payload["messages"]))
