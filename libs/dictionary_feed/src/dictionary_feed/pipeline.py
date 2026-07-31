"""Orchestrate the feed: fetch -> parse -> topic-group -> persist, and load back.

The persisted ``topics.json`` is what the web routes render. We keep the full
raw timeline (``feed.RAW_TIMELINE_PATH``) and each post's raw tweet object so the
"view raw" affordance and any future reprocessing need no refetch.
"""

import json
from datetime import datetime
from datetime import timezone

from dictionary_feed.feed import STATE_DIR
from dictionary_feed.feed import TweetRecord
from dictionary_feed.feed import fetch_raw_timeline
from dictionary_feed.feed import parse_timeline
from dictionary_feed.topics import group_by_topic

DATA_PATH = STATE_DIR / "topics.json"


def _post_dict(record: TweetRecord) -> dict:
    return {
        "id": record.id,
        "name": record.name,
        "screen_name": record.screen_name,
        "text": record.text,
        "likes": record.likes,
        "retweets": record.retweets,
        "url": record.url,
        "retweeted_by": record.retweeted_by,
        "raw": record.raw,
    }


def refresh(count: int = 80) -> dict:
    """Fetch the live feed, group it by topic, persist, and return the payload."""
    raw = fetch_raw_timeline(count)
    records = parse_timeline(raw)
    groups = group_by_topic(records)
    payload = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "feed": "Following",
        "topic_count": len(groups),
        "post_count": len(records),
        "pages": [
            {"topic": topic, "posts": [_post_dict(r) for r in posts]} for topic, posts in groups
        ],
    }
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(json.dumps(payload))
    return payload


def load() -> dict | None:
    """Return the last persisted payload, or None if the feed was never fetched."""
    if not DATA_PATH.exists():
        return None
    return json.loads(DATA_PATH.read_text())


def find_raw(payload: dict, tweet_id: str) -> dict | None:
    for page in payload.get("pages", []):
        for post in page.get("posts", []):
            if post.get("id") == tweet_id:
                return post.get("raw")
    return None
