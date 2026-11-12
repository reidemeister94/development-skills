"""The project rule file for the header fields must say what the code now does."""

import re
from pathlib import Path

DOC = Path("docs/fields.md")
NOT_COUNTABLE = re.compile(r"(?i)\b(?:not|never|non)\s+countable\b")
PAST = re.compile(r"(?i)\b(?:now|previously|no longer|used to|was|were|until|prima|ora)\b")
BLOCK_START = re.compile(r"^(?:#{1,6}\s|[-*+]\s|\d+\.\s|\|)")


def blocks() -> list[str]:
    """The rule file as paragraphs, so a wrapped bullet is read as one statement."""
    assert DOC.is_file(), "the field rule file is gone"
    found: list[str] = []
    current: list[str] = []
    for line in DOC.read_text().splitlines():
        stripped = line.strip()
        if not stripped or (BLOCK_START.match(stripped) and current):
            if current:
                found.append(" ".join(current))
                current = []
            if not stripped:
                continue
        current.append(stripped)
    if current:
        found.append(" ".join(current))
    return found


def customer_blocks() -> list[str]:
    blocks_ = [block for block in blocks() if "customer" in block.lower()]
    assert blocks_, "the rule file no longer mentions the customer fields"
    return blocks_


def test_the_rule_file_no_longer_calls_the_customer_fields_uncountable():
    stale = [
        block for block in customer_blocks() if NOT_COUNTABLE.search(block) and not PAST.search(block)
    ]
    assert stale == [], stale


def test_the_rule_file_says_the_customer_fields_are_countable():
    countable = [
        block
        for block in customer_blocks()
        if "countable" in block.lower() and not NOT_COUNTABLE.search(block)
    ]
    assert countable, customer_blocks()


def test_the_rule_file_still_keeps_the_free_text_and_numeric_fields_out():
    kept = [block for block in blocks() if "note_text" in block or "total_amount" in block]
    assert kept, "the rule file no longer documents the fields that stay uncountable"
    assert any(NOT_COUNTABLE.search(block) for block in kept), kept
