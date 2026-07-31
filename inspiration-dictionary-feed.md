---
title: Dictionary Feed
description: Your real X (Twitter) home timeline rendered as an antique encyclopedia: posts grouped by topic, one topic per page -- you turn pages from topic to topic instead of scrolling an endless stream.
thumbnail: inspiration-dictionary-feed.svg
format: v1
---

# Dictionary Feed

This file is the manifest for the **Dictionary Feed** inspiration (slug:
`dictionary-feed`). It is the one document a future agent reads to understand,
present, and adapt this inspiration. If you are an agent in a mind that was
created from this inspiration, this file is your script: read all of it, then
follow "How to adapt it" below.

## What it is

Your real X (Twitter) home timeline rendered as an antique encyclopedia: posts grouped by topic, one topic per page -- you turn pages from topic to topic instead of scrolling an endless stream.

Dictionary Feed is a paginated reading view of your X/Twitter home timeline,
styled as a page from an antique encyclopedia. It solves the doomscroll: instead
of an infinite stream, your timeline is fetched, grouped into topics, and bound
into pages -- one topic per page. You read it by "turning pages" from one topic
to the next rather than scrolling forever. Each entry shows the post's author,
text, and engagement, and links out to the original post on X as well as to its
raw stored record. When it is running the user opens a single web page: an
encyclopedia-styled spread of the current topic's posts, with page navigation to
move between topics and a refresh action to re-gather the latest timeline.

## How it works

The snapshot includes these paths (each is a repo-root-relative path copied
from the original mind onto a clean default-workspace-template base):

- `libs/dictionary_feed`

`libs/dictionary_feed` is the whole app -- a small synchronous Flask service
plus its data pipeline. Its pieces:

- `runner.py` is the Flask app: it renders all HTML/CSS inline (no template
  files) and serves the encyclopedia reading view behind the system_interface
  proxy at `/service/dictionary-feed/`. Its routes are `/` (the current/first
  topic page), `/topic/<n>` (turn to topic n), `/refresh` (re-gather the
  timeline), and `/raw/<id>` (the raw stored record for a single post).
- `feed.py` handles the X connection. It uses `twikit` for X session-cookie
  handling and then hits X's GraphQL `home_latest_timeline` endpoint directly,
  parsing the JSON itself. It deliberately routes around two twikit breakages
  against X's current site (documented in the module docstring) -- an adapter
  should read that docstring before touching the fetch path.
- `topics.py` groups the parsed posts into topics (`group_by_topic`); this is
  the heuristic that decides what goes on each page.
- `pipeline.py` orchestrates the flow: fetch -> parse -> group -> persist to
  `runtime/dictionary-feed/topics.json`, and loads that payload back. The
  persisted `topics.json` is exactly what the web routes render, so the view
  never refetches to redraw. The full raw timeline and each post's raw tweet
  object are kept alongside it so the "view raw" affordance and any future
  reprocessing need no refetch.

Session cookies live at `runtime/dictionary-feed/cookies.json`.

Wiring at runtime (the clean base does NOT ship this -- an adopter must add it):
a `[program:dictionary-feed]` supervisord block that first runs
`scripts/forward_port.py --name dictionary-feed` and then `uv run
dictionary-feed`, which binds `127.0.0.1:8083`; plus registering
`libs/dictionary_feed` as a `[tool.uv.workspace]` member and a
`[tool.uv.sources]` entry so the `dictionary-feed` entry point resolves.

## Prerequisites

Activation requirements: what the adopting agent must SET UP -- and must
INITIATE ITSELF during setup, before asking how to adapt -- for this
inspiration to run against the new user's own accounts/data. One line per
requirement, in this machine-readable form (greppable by `requires_`):

This fetches a REAL X timeline, so it needs the user's X session cookies. X has
no latchkey connector, so this is a manual secret, not a permission:

- requires_secret: runtime/dictionary-feed/cookies.json (a JSON object with the user's X/Twitter session cookies {"auth_token": "...", "ct0": "..."}, copied from a logged-in x.com browser session; without it the feed cannot be gathered)

## How to adapt it

Instructions for the NEXT agent -- the one adapting this inspiration into a
new mind. This is the `use-inspiration` skill's template path; in short:

1. Read this entire file first, especially "Prerequisites" and "Holes"
   below -- Prerequisites are your SETUP agenda, Holes are your ADAPTATION
   agenda.
2. Present the inspiration to the user in plain, non-technical language: what
   it is, what it does, and what it needs from them (name the Prerequisites).
3. Ask whether they want to use the same connectors (e.g. their own Slack).
   If YES: ACTIVATE FIRST -- initiate every `requires_permission` line NOW
   via a latchkey permission request (see the `latchkey` skill; the request
   opens the approval/login flow in the minds app), wire up any
   `requires_secret` values, start the services, and get the app showing
   THE USER'S OWN DATA. Done for a data-backed app means the user can open it
   and see their own data -- NOT that a service starts or an endpoint returns
   200. Then tell them it is live and to take a look.
4. Only AFTER that (or immediately, if they chose different connectors -- the
   swap is then the first adaptation) ask: "How do you want to adapt it?"
5. Work through each hole interactively, one at a time. Translate each into
   plain language, ask for a decision only when you genuinely need one, and
   resolve the obvious ones yourself.
6. When done, append a dated entry to "Adaptation history" below (never
   rewrite earlier entries) and commit.

## Holes

- **Brittle X-cookie auth and twikit workarounds.** Authentication is manual
  X session cookies that expire and must be re-pasted periodically. On top of
  that, `feed.py` routes around two documented twikit breakages against X's
  current site; if X changes its GraphQL responses again, the fetch/parse path
  in `feed.py` may need updating. A working replacement keeps fresh cookies in
  place and, if fetching breaks, re-checks the `home_latest_timeline` response
  shape against the parsing in `feed.py`.
- **Topic grouping is a heuristic.** `topics.py` (`group_by_topic`) decides how
  posts are bucketed into the encyclopedia's pages. The adopter may want to
  retune this -- the grouping rules, the number/size of topics, or the labels --
  to match how they'd like their own feed organized.
- **Service wiring is not shipped.** The clean base does not include the
  supervisord program or the pyproject workspace/sources entries. The adopter
  must add the `[program:dictionary-feed]` block (running
  `scripts/forward_port.py --name dictionary-feed` then `uv run
  dictionary-feed`, binding `127.0.0.1:8083`) and register
  `libs/dictionary_feed` as a `[tool.uv.workspace]` member plus a
  `[tool.uv.sources]` entry, as described in "How it works".

## Adaptation history

Each mind that adapts this inspiration appends one dated entry below. Earlier
entries are never rewritten.
