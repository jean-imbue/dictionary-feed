"""Pull and parse the logged-in user's X (Twitter) home timeline.

We use ``twikit`` only for session-cookie handling and for the GraphQL endpoint
metadata (query id + feature flags). Two pieces of twikit are broken against
X's current site, so we work around them here:

- Its "client transaction id" generator scrapes a homepage script that X no
  longer ships in the expected format. X does not strictly validate that header
  on the timeline endpoint, so we skip the broken init and send a plausible
  placeholder id instead (see ``_configure_client``).
- Its response-model parsing raises ``KeyError`` on X's current schema, so we
  call the raw GraphQL layer (``client.gql.home_latest_timeline``) and parse the
  JSON ourselves (see ``parse_timeline``).

Both are documented breakages we route around deliberately; if X starts
enforcing the transaction id, ``_configure_client`` is where that fix goes.
"""

import asyncio
import base64
import json
import os
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path

from twikit import Client

STATE_DIR = Path("runtime/dictionary-feed")
COOKIES_PATH = STATE_DIR / "cookies.json"
RAW_TIMELINE_PATH = STATE_DIR / "timeline_raw.json"


class DictionaryFeedError(Exception):
    """Raised when the feed cannot be fetched or parsed."""


@dataclass(frozen=True)
class TweetRecord:
    id: str
    name: str
    screen_name: str
    text: str
    likes: int
    retweets: int
    created_at: str
    url: str
    retweeted_by: str | None = None
    raw: dict = field(default_factory=dict, repr=False)


def _configure_client(client: Client) -> None:
    """Neutralise twikit's broken transaction-id init (see module docstring)."""
    client.client_transaction.home_page_response = True
    client.client_transaction.generate_transaction_id = (
        lambda *args, **kwargs: base64.b64encode(os.urandom(70)).decode()
    )


async def _afetch(count: int) -> dict:
    creds = json.loads(COOKIES_PATH.read_text())
    client = Client("en-US")
    client.set_cookies({"auth_token": creds["auth_token"], "ct0": creds["ct0"]})
    _configure_client(client)
    data, _ = await client.gql.home_latest_timeline(count, None, None)
    return data


def fetch_raw_timeline(count: int = 80) -> dict:
    """Fetch the reverse-chronological ("Following") home timeline as raw JSON."""
    if not COOKIES_PATH.exists():
        raise DictionaryFeedError(
            f"No X session cookies at {COOKIES_PATH}. Paste your auth_token and ct0 first."
        )
    try:
        data = asyncio.run(_afetch(count))
    except Exception as exc:  # twikit/httpx raise a wide variety here
        raise DictionaryFeedError(f"Failed to fetch timeline from X: {exc}") from exc
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    RAW_TIMELINE_PATH.write_text(json.dumps(data))
    return data


def _unwrap(result: dict | None) -> dict | None:
    if not result:
        return None
    if result.get("__typename") == "TweetWithVisibilityResults":
        return result.get("tweet")
    return result


def _user_of(tweet: dict) -> tuple[str, str]:
    core = ((tweet.get("core") or {}).get("user_results") or {}).get("result") or {}
    inner = core.get("core") or {}
    legacy = core.get("legacy") or {}
    name = inner.get("name") or legacy.get("name") or ""
    screen = inner.get("screen_name") or legacy.get("screen_name") or ""
    return name, screen


def _clean_text(tweet: dict, legacy: dict) -> str:
    # Long posts carry their full body in note_tweet rather than legacy.full_text.
    note = (
        (((tweet.get("note_tweet") or {}).get("note_tweet_results") or {}).get("result") or {}).get(
            "text"
        )
    )
    text = note or legacy.get("full_text", "") or ""
    entities = legacy.get("entities") or {}
    for link in entities.get("urls") or []:
        short, expanded = link.get("url"), link.get("expanded_url")
        if short and expanded:
            text = text.replace(short, expanded)
    # Media shows up as a trailing t.co link with no expansion; drop it.
    for media in entities.get("media") or []:
        short = media.get("url")
        if short:
            text = text.replace(short, "")
    return text.strip()


def _to_record(result: dict | None, retweeted_by: str | None = None) -> TweetRecord | None:
    tweet = _unwrap(result)
    if not tweet or tweet.get("__typename") != "Tweet":
        return None
    legacy = tweet.get("legacy") or {}
    inner_rt = (legacy.get("retweeted_status_result") or {}).get("result")
    if inner_rt:
        sharer, _ = _user_of(tweet)
        return _to_record(inner_rt, retweeted_by=sharer)
    name, screen = _user_of(tweet)
    tid = legacy.get("id_str") or tweet.get("rest_id") or ""
    return TweetRecord(
        id=tid,
        name=name,
        screen_name=screen,
        text=_clean_text(tweet, legacy),
        likes=int(legacy.get("favorite_count") or 0),
        retweets=int(legacy.get("retweet_count") or 0),
        created_at=legacy.get("created_at", ""),
        url=f"https://x.com/{screen}/status/{tid}" if screen and tid else "",
        retweeted_by=retweeted_by,
        raw=tweet,
    )


def parse_timeline(data: dict) -> list[TweetRecord]:
    """Extract individual tweets from a raw home-timeline payload, in feed order.

    Skips non-tweet modules (who-to-follow, promoted content) and de-duplicates.
    """
    try:
        instructions = data["data"]["home"]["home_timeline_urt"]["instructions"]
    except (KeyError, TypeError) as exc:
        raise DictionaryFeedError(f"Unexpected timeline shape from X: {exc}") from exc

    entries: list[dict] = []
    for instruction in instructions:
        if instruction.get("type") == "TimelineAddEntries":
            entries = instruction.get("entries", [])

    records: list[TweetRecord] = []
    seen: set[str] = set()
    for entry in entries:
        content = entry.get("content", {})
        if content.get("entryType") != "TimelineTimelineItem":
            continue
        result = ((content.get("itemContent") or {}).get("tweet_results") or {}).get("result")
        record = _to_record(result)
        if record and record.text and record.id not in seen:
            seen.add(record.id)
            records.append(record)
    return records
