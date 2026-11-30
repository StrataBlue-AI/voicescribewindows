"""Custom vocabulary: names and jargon the model should get right.

Each config entry is either a term ("StrataBlue") or an explicit replacement
("strata blue => StrataBlue"). Whisper also gets the terms as a prompt.
Parakeet has no prompt input, so it relies on the replacement pass alone.
"""

import re

_ARROW = re.compile(r"\s*(?:=>|->)\s*")


def parse(entries: list[str]) -> tuple[list[str], list[tuple[re.Pattern, str]]]:
    """Return (terms, replacement rules) from the config list."""
    terms: list[str] = []
    rules: list[tuple[re.Pattern, str]] = []
    for raw in entries or []:
        entry = (raw or "").strip()
        if not entry or entry.startswith("#"):
            continue
        parts = _ARROW.split(entry, maxsplit=1)
        if len(parts) == 2 and parts[0] and parts[1]:
            wrong, right = parts
            rules.append((_phrase_pattern(wrong), right))
            terms.append(right)
            continue
        terms.append(entry)
        rules.append((_term_pattern(entry), entry))
    return terms, rules


def _boundary(pattern: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + pattern + r"(?!\w)", re.IGNORECASE)


def _phrase_pattern(phrase: str) -> re.Pattern:
    words = phrase.split()
    return _boundary(r"[\s\-]*".join(re.escape(w) for w in words))


def _term_pattern(term: str) -> re.Pattern:
    """Match the term in any casing, and split forms of CamelCase / multi-word terms.

    "StrataBlue" matches "stratablue", "Strata Blue", "strata-blue".
    "Open AI" matches "openai", "open-ai".
    """
    pieces = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+|[^\sA-Za-z\d]+", term)
    if len(pieces) <= 1:
        return _boundary(re.escape(term))
    return _boundary(r"[\s\-]?".join(re.escape(p) for p in pieces))


def build_prompt(terms: list[str]) -> str | None:
    """Whisper initial_prompt: a short glossary steers spelling of names."""
    if not terms:
        return None
    # Whisper's prompt window is ~224 tokens; keep it well under that.
    prompt = "Glossary: " + ", ".join(dict.fromkeys(terms)) + "."
    return prompt[:600]


def apply(text: str, rules: list[tuple[re.Pattern, str]]) -> str:
    for pattern, replacement in rules:
        text = pattern.sub(lambda _m, r=replacement: r, text)
    return text
