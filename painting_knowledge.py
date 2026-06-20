"""Small painting knowledge base used as local training context."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


DATA_PATH = Path(__file__).with_name("data").joinpath("painting_knowledge.json")


@dataclass(frozen=True)
class PaintingTopic:
    title: str
    keywords: tuple[str, ...]
    summary: str


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-zA-Z\u0C00-\u0C7F]{3,}", text.lower()))


@lru_cache(maxsize=1)
def load_painting_topics() -> tuple[PaintingTopic, ...]:
    if not DATA_PATH.exists():
        return ()

    with DATA_PATH.open("r", encoding="utf-8") as fh:
        rows = json.load(fh)

    topics: list[PaintingTopic] = []
    for row in rows:
        topics.append(
            PaintingTopic(
                title=str(row.get("title", "")).strip(),
                keywords=tuple(str(k).lower() for k in row.get("keywords", [])),
                summary=str(row.get("summary", "")).strip(),
            )
        )
    return tuple(t for t in topics if t.title and t.summary)


def find_painting_context(query: str, max_topics: int = 2) -> str:
    """Return concise painting context that matches the user's message."""
    query_tokens = _tokens(query)
    query_lower = query.lower()
    if not query_tokens:
        return ""

    ranked: list[tuple[int, PaintingTopic]] = []
    for topic in load_painting_topics():
        keyword_hits = 0
        for keyword in topic.keywords:
            keyword_tokens = _tokens(keyword)
            if " " in keyword:
                keyword_hits += 1 if keyword in query_lower else 0
            else:
                keyword_hits += 1 if keyword in query_tokens else 0

        title_hits = len(query_tokens & _tokens(topic.title))
        summary_hits = len(query_tokens & _tokens(topic.summary))
        score = keyword_hits * 5 + title_hits * 3 + summary_hits
        if score:
            ranked.append((score, topic))

    ranked.sort(key=lambda item: item[0], reverse=True)
    selected = [topic for _, topic in ranked[:max_topics]]
    return "\n".join(f"{topic.title}: {topic.summary}" for topic in selected)
