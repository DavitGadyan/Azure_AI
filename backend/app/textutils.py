"""One tokenizer, used everywhere text is compared to text.

Retrieval scoring, the grounding check and the local development model all need to
decide which words in a passage carry meaning. When each did it slightly differently
the results disagreed in ways that were hard to reason about — a question could score
well against a document it shared nothing with but "what is the of", and the grounding
check would then happily confirm it. One implementation, one stopword list.
"""

from __future__ import annotations

import re

_WORD = re.compile(r"[a-z0-9']+")

# Function words carry no topical signal. Keeping them in a similarity score means
# every sentence resembles every other sentence, which is how an unrelated document
# ends up as the best match for a question about something else entirely.
STOPWORDS = frozenset(
    {
        "a",
        "about",
        "after",
        "all",
        "also",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "because",
        "been",
        "before",
        "being",
        "but",
        "by",
        "can",
        "cannot",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "done",
        "down",
        "during",
        "each",
        "few",
        "for",
        "from",
        "further",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "him",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "itself",
        "just",
        "may",
        "me",
        "might",
        "more",
        "most",
        "must",
        "my",
        "need",
        "needs",
        "no",
        "nor",
        "not",
        "now",
        "of",
        "off",
        "ok",
        "okay",
        "on",
        "once",
        "only",
        "or",
        "other",
        "otherwise",
        "our",
        "ours",
        "out",
        "over",
        "own",
        "please",
        "require",
        "required",
        "same",
        "shall",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "until",
        "up",
        "us",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "yes",
        "you",
        "your",
        "yours",
    }
)


def tokens(text: str) -> list[str]:
    """Every word, lowercased. Used where exact terms matter."""
    return _WORD.findall(text.lower())


def content_tokens(text: str, *, min_length: int = 3) -> list[str]:
    """Only the words that carry topic. Used for similarity and grounding."""
    return [
        token
        for token in _WORD.findall(text.lower())
        if len(token) >= min_length and token not in STOPWORDS
    ]
