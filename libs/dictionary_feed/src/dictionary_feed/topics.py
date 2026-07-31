"""Sort tweets into topics with a single LLM call, and group them for display.

Real tweets do not carry a topic, so we ask Claude to label each one, then group
the feed by label -- turning a chronological stream into encyclopedia-style
articles. This is a one-shot completion (no agency); the deployment is keyed, so
we call litellm directly.
"""

import json
import os
import re

from litellm import completion

from dictionary_feed.feed import TweetRecord

_MODEL = "claude-haiku-4-5"
# This deployment routes Claude through a proxy given by ANTHROPIC_BASE_URL;
# litellm does not read that var itself, and a trailing slash breaks its path.
_API_BASE = os.environ.get("ANTHROPIC_BASE_URL", "").rstrip("/") or None

_SYSTEM = (
    "You are a librarian cataloguing short social-media posts into topics for an "
    "encyclopedia. Given a numbered list of posts, assign each post a single "
    "topic label. Rules: labels are 1-3 words, Title Case, broad enough that "
    "several posts share them (aim for roughly 5-12 distinct topics total across "
    "the list); reuse a label whenever posts are about the same subject; prefer "
    "concrete subjects (e.g. 'Artificial Intelligence', 'Startups', 'Politics', "
    "'Sports', 'Personal Life', 'Humor') over vague ones. Respond with ONLY a "
    "JSON array of objects, each {\"i\": <post number>, \"topic\": <label>}, "
    "covering every post number exactly once."
)


def _parse_assignments(text: str, count: int) -> dict[int, str]:
    snippet = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", snippet, re.DOTALL)
    if fence:
        snippet = fence.group(1).strip()
    start, end = snippet.find("["), snippet.rfind("]")
    if start != -1 and end != -1:
        snippet = snippet[start : end + 1]
    mapping: dict[int, str] = {}
    for item in json.loads(snippet):
        index = int(item["i"])
        label = str(item["topic"]).strip()
        if 0 <= index < count and label:
            mapping[index] = label
    return mapping


def classify(records: list[TweetRecord]) -> dict[int, str]:
    """Return a mapping of record index -> topic label."""
    if not records:
        return {}
    lines = [f"{i}. {r.name}: {r.text[:280]}" for i, r in enumerate(records)]
    resp = completion(
        model=_MODEL,
        api_base=_API_BASE,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": "\n".join(lines)},
        ],
        temperature=0,
    )
    return _parse_assignments(resp.choices[0].message.content, len(records))


def group_by_topic(records: list[TweetRecord]) -> list[tuple[str, list[TweetRecord]]]:
    """Classify and group records into (topic, posts) pairs, topics alphabetical."""
    assignments = classify(records)
    groups: dict[str, list[TweetRecord]] = {}
    for index, record in enumerate(records):
        topic = assignments.get(index, "Miscellany")
        groups.setdefault(topic, []).append(record)
    return [(topic, groups[topic]) for topic in sorted(groups, key=str.lower)]
