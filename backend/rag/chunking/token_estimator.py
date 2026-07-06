_CHARS_PER_TOKEN = 4.0


def estimate_tokens(text: str) -> int:
    """Approximate token count without a tokenizer dependency, using OpenAI's
    documented rule of thumb of ~4 characters per token for English text. Good
    enough for chunk-size bucketing; not an exact BPE count."""
    if not text:
        return 0
    return max(1, round(len(text) / _CHARS_PER_TOKEN))


def tokens_to_chars(tokens: int) -> int:
    return round(tokens * _CHARS_PER_TOKEN)
