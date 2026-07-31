"""A paginated feed of your real X (Twitter) home timeline, styled as an antique
encyclopedia: posts are grouped by topic and each page is a single topic -- you
turn pages from topic to topic instead of scrolling an endless stream.

Services run from /mngr/code (the repo root). Conventions:

- Runtime state files (cookies, the fetched timeline, the grouped payload) live
  under ``runtime/dictionary-feed/`` via cwd-relative paths (see ``feed``/
  ``pipeline``). Do NOT use ``Path(__file__)``-based paths for runtime state.
- Static assets shipped alongside this file would use
  ``Path(__file__).parent / "assets/..."``; this service ships none.

This is a synchronous Flask app served by the threaded Werkzeug server. The
system_interface proxy at ``/service/dictionary-feed/`` rewrites absolute paths
in served HTML, so the app serves at ``/`` and links with absolute paths.
"""

import html
import json

from flask import Flask
from flask import Response

from dictionary_feed.feed import DictionaryFeedError
from dictionary_feed import pipeline

app = Flask("dictionary_feed", static_folder=None)


_STYLE = """
  :root {
    --paper: #ece9e1;
    --paper-hi: #f5f3ec;
    --paper-lo: #dbd7cc;
    --ink: #141210;
    --ink-soft: #3a3630;
    --rule: #8c877c;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; height: 100%; }
  body {
    background: #2f2c27;
    color: var(--ink);
    font-family: "Source Serif 4", Georgia, serif;
    padding: 22px;
    -webkit-font-smoothing: antialiased;
  }
  a { color: inherit; }
  .page {
    position: relative;
    max-width: 960px;
    margin: 0 auto;
    padding: 26px 40px 22px;
    background:
      radial-gradient(circle at 18% 24%, rgba(40,36,30,0.10), transparent 9%),
      radial-gradient(circle at 74% 62%, rgba(40,36,30,0.09), transparent 7%),
      radial-gradient(circle at 40% 82%, rgba(40,36,30,0.08), transparent 8%),
      radial-gradient(circle at 88% 14%, rgba(40,36,30,0.07), transparent 6%),
      radial-gradient(circle at 8% 70%, rgba(40,36,30,0.07), transparent 6%),
      radial-gradient(ellipse at 50% 50%, var(--paper-hi), var(--paper) 62%, var(--paper-lo) 100%);
    box-shadow:
      inset 0 0 60px rgba(30,26,20,0.18),
      inset 0 0 4px rgba(20,18,14,0.35),
      0 14px 40px rgba(0,0,0,0.5);
    border: 1px solid #b7b1a4;
  }
  .page::before {
    content: "";
    position: absolute;
    inset: 0;
    pointer-events: none;
    opacity: 0.45;
    mix-blend-mode: multiply;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='300' height='300'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix type='saturate' values='0'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
  }
  .page > * { position: relative; z-index: 1; }
  .masthead {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    font-variant: small-caps;
    letter-spacing: 0.12em;
    font-size: 11px;
    color: var(--ink-soft);
    border-bottom: 1px solid var(--rule);
    padding-bottom: 4px;
  }
  .masthead a { text-decoration: none; border-bottom: 1px dotted var(--rule); }
  .article-title {
    font-family: "Playfair Display", serif;
    font-weight: 900;
    text-transform: uppercase;
    letter-spacing: 0.02em;
    font-size: 46px;
    line-height: 1.02;
    margin: 16px 0 2px;
    text-align: center;
  }
  .article-sub {
    text-align: center;
    font-size: 12px;
    color: var(--ink-soft);
    letter-spacing: 0.06em;
    margin-bottom: 14px;
  }
  .rule-double {
    border-top: 1px solid var(--rule);
    border-bottom: 3px double var(--ink);
    height: 3px;
    margin-bottom: 15px;
  }
  .cols {
    column-count: 2;
    column-gap: 32px;
    column-rule: 1px solid var(--rule);
    text-align: justify;
    hyphens: auto;
    -webkit-hyphens: auto;
  }
  @media (max-width: 620px) { .cols { column-count: 1; } }
  .entry {
    break-inside: avoid;
    margin: 0 0 8px;
    font-size: 13.5px;
    line-height: 1.36;
    color: var(--ink);
    text-indent: 12px;
  }
  .entry .name { font-family: "Playfair Display", serif; font-weight: 700; }
  .entry .handle { font-style: italic; color: var(--ink-soft); }
  .entry .handle::after { content: "\\00a0\\2014\\00a0"; font-style: normal; }
  .entry .via { font-style: italic; color: var(--ink-soft); font-size: 11.5px; }
  .entry .likes { font-variant-numeric: oldstyle-nums; color: var(--ink-soft); white-space: nowrap; }
  .entry .src, .entry .raw {
    text-decoration: none;
    color: var(--ink-soft);
    font-size: 11px;
    margin-left: 3px;
    opacity: 0.55;
  }
  .entry .src:hover, .entry .raw:hover { opacity: 1; }
  .colophon {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    border-top: 1px solid var(--rule);
    margin-top: 14px;
    padding-top: 8px;
    font-size: 13px;
  }
  .turn { color: var(--ink); text-decoration: none; }
  .turn .lbl { font-variant: small-caps; letter-spacing: 0.08em; color: var(--ink-soft); font-size: 10px; display: block; }
  .turn .who { font-family: "Playfair Display", serif; font-weight: 700; }
  .turn.next { text-align: right; }
  .turn[aria-disabled="true"] { color: #a49d8f; pointer-events: none; }
  .page-no {
    font-family: "Playfair Display", serif;
    font-weight: 700;
    font-size: 16px;
    text-align: center;
    color: var(--ink);
    white-space: nowrap;
  }
  .page-no span { font-weight: 400; font-style: italic; font-size: 12px; }
  .center-note { text-align: center; padding: 60px 20px; }
  .center-note .big { font-family: "Playfair Display", serif; font-size: 30px; margin-bottom: 10px; }
  .center-note a.action {
    display: inline-block;
    margin-top: 16px;
    font-variant: small-caps;
    letter-spacing: 0.1em;
    border: 1px solid var(--ink);
    padding: 8px 20px;
    text-decoration: none;
  }
  pre.raw-json {
    white-space: pre-wrap;
    word-break: break-word;
    font-family: "SFMono-Regular", ui-monospace, Menlo, Consolas, monospace;
    font-size: 12px;
    line-height: 1.45;
    background: rgba(255,255,255,0.35);
    border: 1px solid var(--rule);
    padding: 16px;
  }
"""

_HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%%TITLE%%</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,600;0,700;0,900;1,600&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&display=swap" rel="stylesheet">
<style>%%STYLE%%</style>
</head>
<body>
<main class="page">
"""

_FOOT = """
</main>
</body>
</html>"""


def _document(title: str, body: str) -> str:
    return _HEAD.replace("%%TITLE%%", html.escape(title)).replace("%%STYLE%%", _STYLE) + body + _FOOT


def _render_entry(post: dict) -> str:
    name = html.escape(post.get("name") or "")
    screen = html.escape(post.get("screen_name") or "")
    text = html.escape((post.get("text") or "").replace("\n", " ")).strip()
    likes = int(post.get("likes") or 0)
    url = html.escape(post.get("url") or "")
    tid = html.escape(post.get("id") or "")
    via = ""
    if post.get("retweeted_by"):
        via = f'<span class="via">shared by {html.escape(post["retweeted_by"])}: </span>'
    src = f'<a class="src" href="{url}" target="_blank" rel="noopener" title="Open on X">&#8599;</a>' if url else ""
    raw = f'<a class="raw" href="/raw/{tid}" title="View the raw record">&#182;</a>' if tid else ""
    return (
        '<p class="entry">'
        f'{via}<span class="name">{name}</span> '
        f'<span class="handle">@{screen}</span>'
        f'<span class="def">{text}</span> '
        f'<span class="likes">&#9825;{likes}</span>{src}{raw}'
        "</p>"
    )


def _masthead(payload: dict) -> str:
    fetched = html.escape((payload.get("fetched_at") or "")[:10])
    feed = html.escape(payload.get("feed") or "Following")
    return (
        '<div class="masthead">'
        f"<span>Encyclopedia of Your Feed &middot; {feed}</span>"
        f'<span>Revised {fetched} &middot; <a href="/refresh">gather anew</a></span>'
        "</div>"
    )


def _render_topic_page(payload: dict, index: int) -> str:
    pages = payload.get("pages", [])
    total = len(pages)
    current = pages[index]
    posts = current["posts"]
    entries = "\n".join(_render_entry(p) for p in posts)
    prev_topic = pages[index - 1]["topic"] if index > 0 else ""
    next_topic = pages[index + 1]["topic"] if index < total - 1 else ""

    prev_html = (
        f'<a class="turn prev" href="/topic/{index}"><span class="lbl">&lsaquo; preceding</span>'
        f'<span class="who">{html.escape(prev_topic)}</span></a>'
        if prev_topic
        else '<span class="turn prev" aria-disabled="true"><span class="lbl">&lsaquo; preceding</span>'
        '<span class="who">&mdash;</span></span>'
    )
    next_html = (
        f'<a class="turn next" href="/topic/{index + 2}"><span class="lbl">following &rsaquo;</span>'
        f'<span class="who">{html.escape(next_topic)}</span></a>'
        if next_topic
        else '<span class="turn next" aria-disabled="true"><span class="lbl">following &rsaquo;</span>'
        '<span class="who">&mdash;</span></span>'
    )

    count = len(posts)
    body = (
        f"{_masthead(payload)}"
        f'<h1 class="article-title">{html.escape(current["topic"])}</h1>'
        f'<div class="article-sub">{count} remark{"s" if count != 1 else ""} collected under this head</div>'
        '<div class="rule-double"></div>'
        f'<section class="cols">{entries}</section>'
        '<div class="colophon">'
        f"{prev_html}"
        f'<div class="page-no">{index + 1} <span>of {total}</span></div>'
        f"{next_html}"
        "</div>"
    )
    return _document(f"{current['topic']} — Encyclopedia of Your Feed", body)


def _empty_page(message: str, action_label: str = "Gather my feed") -> str:
    body = (
        '<div class="center-note">'
        f'<div class="big">Nothing collected yet</div>'
        f"<p>{html.escape(message)}</p>"
        f'<a class="action" href="/refresh">{html.escape(action_label)}</a>'
        "</div>"
    )
    return _document("Encyclopedia of Your Feed", body)


@app.route("/")
def index() -> Response:
    payload = pipeline.load()
    if not payload or not payload.get("pages"):
        return Response(_empty_page("Gather your Twitter feed to begin."), mimetype="text/html")
    return Response(_render_topic_page(payload, 0), mimetype="text/html")


@app.route("/topic/<int:number>")
def topic(number: int) -> Response:
    payload = pipeline.load()
    if not payload or not payload.get("pages"):
        return Response(_empty_page("Gather your Twitter feed to begin."), mimetype="text/html")
    pages = payload["pages"]
    index_ = number - 1
    if index_ < 0 or index_ >= len(pages):
        index_ = 0
    return Response(_render_topic_page(payload, index_), mimetype="text/html")


@app.route("/refresh")
def refresh() -> Response:
    try:
        payload = pipeline.refresh()
    except DictionaryFeedError as exc:
        return Response(
            _empty_page(f"Could not gather your feed: {exc}", action_label="Try again"),
            mimetype="text/html",
        )
    if not payload.get("pages"):
        return Response(
            _empty_page("Your feed came back empty. Try gathering again."), mimetype="text/html"
        )
    return Response(_render_topic_page(payload, 0), mimetype="text/html")


@app.route("/raw/<tweet_id>")
def raw(tweet_id: str) -> Response:
    payload = pipeline.load()
    record = pipeline.find_raw(payload, tweet_id) if payload else None
    if record is None:
        return Response(_document("Not found", '<div class="center-note">No such record.</div>'), status=404, mimetype="text/html")
    pretty = html.escape(json.dumps(record, indent=2, ensure_ascii=False))
    url = ""
    for page in payload.get("pages", []):
        for post in page.get("posts", []):
            if post.get("id") == tweet_id:
                url = post.get("url") or ""
    link = f'<p><a href="{html.escape(url)}" target="_blank" rel="noopener">Open this post on X &#8599;</a></p>' if url else ""
    body = f'<div class="masthead"><span>Raw record</span><span><a href="/">&lsaquo; back</a></span></div>{link}<pre class="raw-json">{pretty}</pre>'
    return Response(_document("Raw record", body), mimetype="text/html")


@app.route("/health")
def health() -> Response:
    return Response('{"status": "ok"}', mimetype="application/json")


def main() -> None:
    from werkzeug.serving import run_simple

    run_simple("127.0.0.1", 8083, app, threaded=True, use_reloader=False, use_debugger=False)


if __name__ == "__main__":
    main()
