#!/usr/bin/env python3
"""
arXiv daily paper digest mailer

For each topic in topics.yaml, fetches newly announced arXiv papers, then
  Stage 1: Claude Haiku scores every paper against that topic
  Stage 2: Claude Sonnet writes English summaries with Korean translations for the
           top 2-3 picks per topic and suggests new keywords to try tomorrow
It emails the result and saves it under site/data/ for the homepage.

Usage:
    python paper_digest.py            # run, send the email, save the archive
    python paper_digest.py --dry-run  # write digest_preview.html and .json only (for testing)
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import smtplib
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from html import escape
from zoneinfo import ZoneInfo

import anthropic
import feedparser
import requests
from dotenv import load_dotenv

from topics import (BASE_DIR, SITE_DATA_DIR, homepage_settings, keyword_issue_url,
                    load_config, load_topics, topic_key)

SEEN_PATH = BASE_DIR / "seen.json"
DIGESTS_DIR = SITE_DATA_DIR / "digests"
INDEX_PATH = SITE_DATA_DIR / "index.json"
PREVIEW_HTML = BASE_DIR / "digest_preview.html"
PREVIEW_JSON = BASE_DIR / "digest_preview.json"
ARXIV_API = "https://export.arxiv.org/api/query"
ARXIV_GAP_SECONDS = 3.0          # arXiv API terms of use: at least 3 seconds between requests
RETRY_STATUS = {429, 500, 502, 503, 504}
SEEN_RETENTION_DAYS = 30

# Relevance strip colors (inferno colormap, low to high), shared with the homepage
RAMP = ["#10092d", "#2b0b57", "#4a0c6b", "#69166e", "#85216b",
        "#a22b62", "#bd3853", "#d54a41", "#ea632a", "#f68013"]

log = logging.getLogger("paper_digest")


# ─────────────────────────────────────────────
# State: which papers were scored (per topic) and which were sent
# ─────────────────────────────────────────────
def load_seen() -> dict:
    empty = {"version": 2, "scored": {}, "sent": {}}
    if not SEEN_PATH.exists():
        return empty
    try:
        data = json.loads(SEEN_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        log.warning("seen.json is damaged; starting fresh.")
        return empty
    if isinstance(data, dict) and data.get("version") == 2:
        return {"version": 2, "scored": dict(data.get("scored") or {}), "sent": dict(data.get("sent") or {})}
    if isinstance(data, dict):
        # Older single-topic format {paper_id: date}: treat those papers as already handled
        return {"version": 2, "scored": {}, "sent": {k: v for k, v in data.items() if isinstance(v, str)}}
    return empty


def save_seen(seen: dict) -> None:
    cutoff = (datetime.now() - timedelta(days=SEEN_RETENTION_DAYS)).strftime("%Y-%m-%d")
    pruned = {
        "version": 2,
        "scored": {k: v for k, v in seen["scored"].items() if v >= cutoff},
        "sent": {k: v for k, v in seen["sent"].items() if v >= cutoff},
    }
    tmp = SEEN_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(pruned, indent=0, sort_keys=True), encoding="utf-8")
    tmp.replace(SEEN_PATH)


# ─────────────────────────────────────────────
# 1. Fetch papers from arXiv
# ─────────────────────────────────────────────
class ArxivError(RuntimeError):
    pass


_last_request_at = 0.0


def _throttle() -> None:
    global _last_request_at
    wait = ARXIV_GAP_SECONDS - (time.monotonic() - _last_request_at)
    if wait > 0:
        time.sleep(wait)
    _last_request_at = time.monotonic()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _normalize_id(raw: str) -> str:
    """'http://arxiv.org/abs/2401.12345v2' → '2401.12345'"""
    return re.sub(r"v\d+$", "", raw.split("/abs/")[-1].strip())


def _query_arxiv(params: dict, retries: int = 4):
    rechecked_empty = False
    last_error = "unknown error"
    for attempt in range(1, retries + 1):
        _throttle()
        try:
            resp = requests.get(ARXIV_API, params=params, timeout=60,
                                headers={"User-Agent": "paper-digest/2.0 (personal use)"})
        except requests.RequestException as e:
            last_error = str(e)
        else:
            if resp.status_code in RETRY_STATUS:
                last_error = f"HTTP {resp.status_code}"
            elif resp.status_code >= 400:
                raise ArxivError(f"arXiv returned HTTP {resp.status_code} for {params['search_query']!r}")
            else:
                feed = feedparser.parse(resp.text)
                if feed.entries and "/api/errors" in feed.entries[0].get("id", ""):
                    raise ArxivError(f"arXiv rejected the query {params['search_query']!r}: "
                                     f"{_clean(feed.entries[0].get('summary', ''))}")
                if feed.entries or params["start"] > 0 or rechecked_empty or attempt == retries:
                    return feed
                # The API sometimes returns an empty first page transiently; ask once more
                rechecked_empty = True
                log.info("arXiv returned no results; checking once more")
                continue
        log.warning("arXiv request failed (attempt %d/%d): %s", attempt, retries, last_error)
        if attempt < retries:
            time.sleep(10 * attempt)
    raise ArxivError(f"Could not fetch papers from arXiv after {retries} attempts ({last_error}).")


def _query_term(keyword: str) -> str:
    term = re.sub(r"[^\w\s\-.]", " ", keyword)
    term = re.sub(r"\s+", " ", term).strip()
    return f'"{term}"' if re.search(r"[\s\-]", term) else term


def build_query(topic: dict) -> str:
    cats = " OR ".join(f"cat:{c}" for c in topic["categories"])
    if not topic.get("prefilter", True):
        return cats
    terms = [t for t in (_query_term(k) for k in topic["keywords"]) if t]
    fields = " OR ".join(f"{field}:{t}" for t in terms for field in ("ti", "abs"))
    return f"({cats}) AND ({fields})" if fields else cats


def fetch_arxiv(query: str, lookback_days: int, page_size: int = 200, max_total: int = 600) -> list[dict]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    papers: list[dict] = []
    start = 0
    while start < max_total:
        params = {"search_query": query, "sortBy": "submittedDate", "sortOrder": "descending",
                  "start": start, "max_results": page_size}
        try:
            feed = _query_arxiv(params)
        except ArxivError as e:
            if start == 0:
                raise
            log.warning("Stopped paging after %d papers: %s", len(papers), e)
            break
        reached_cutoff = False
        for e in feed.entries:
            if not e.get("published_parsed"):
                continue
            published = datetime(*e.published_parsed[:6], tzinfo=timezone.utc)
            if published < cutoff:
                reached_cutoff = True
                break
            arxiv_id = _normalize_id(e.id)
            papers.append({
                "id": arxiv_id,
                "title": _clean(e.get("title")),
                "abstract": _clean(e.get("summary")),
                "authors": [a.get("name", "") for a in e.get("authors", [])],
                "categories": [t.get("term", "") for t in e.get("tags", [])],
                "published": published.strftime("%Y-%m-%d"),
                "url": f"https://arxiv.org/abs/{arxiv_id}",
                "pdf": f"https://arxiv.org/pdf/{arxiv_id}",
            })
        if reached_cutoff or len(feed.entries) < page_size:
            break
        start += page_size
    return papers


# ─────────────────────────────────────────────
# 2. Score (stage 1), then summarize and suggest keywords (stage 2)
# ─────────────────────────────────────────────
SCORE_SCHEMA = {
    "type": "object",
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "score": {"type": "integer"}},
                "required": ["id", "score"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["results"],
    "additionalProperties": False,
}

DIGEST_SCHEMA = {
    "type": "object",
    "properties": {
        "summaries": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "summary_en": {"type": "string"},
                               "summary_ko": {"type": "string"}},
                "required": ["id", "summary_en", "summary_ko"],
                "additionalProperties": False,
            },
        },
        "keyword_suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"keyword": {"type": "string"}, "reason_en": {"type": "string"},
                               "reason_ko": {"type": "string"}},
                "required": ["keyword", "reason_en", "reason_ko"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summaries", "keyword_suggestions"],
    "additionalProperties": False,
}

SCORE_SYSTEM = """You curate new arXiv papers for one researcher. Rate how worth reading each paper is \
for the topic below.

<background>
{profile}
</background>

<topic>
Name: {name}
{description}Keywords: {keywords}
</topic>

Return every input paper with its id exactly as given and an integer score from 0 to 10, judged against this topic:
    10   = squarely on the topic; must read
    7-9  = directly relevant, with methods, results or data the researcher can use for this topic
    4-6  = same broad field, only indirectly relevant
    0-3  = barely related
Raise the score when a paper actually studies the concepts behind the keywords; a keyword that only appears \
in passing earns nothing. Judge by what the abstract reports, not by buzzwords in the title. The background \
describes the researcher in general; where it disagrees with the topic, follow the topic."""

DIGEST_SYSTEM = """You write one researcher's daily arXiv digest for the topic below.

<background>
{profile}
</background>

<topic>
Name: {name}
{description}Current keywords: {keywords}
</topic>

1. summaries: for every paper in <picks>, write summary_en in English, 2-3 sentences: what the paper did \
and found, then how it helps this researcher's work on the topic. Then write summary_ko, a natural Korean \
translation of summary_en; keep technical terms in English where Korean physicists and engineers would. \
Use only what the abstract says.
2. keyword_suggestions: propose 2-3 new search keywords for tomorrow's digest on this topic, taken from the \
specific methods, materials, phenomena or techniques in today's relevant papers (<picks> and <related>). \
Each keyword is a short English search term of 1-4 words, is not already in the current keywords, and is \
specific enough to find similar papers on arXiv; avoid generic words like "dynamics" or "materials". \
Give reason_en, one English sentence under 20 words on why it is worth tracking, and reason_ko, its \
Korean translation."""


def _call_json(client, model: str, effort: str, system: str, user: str, schema: dict, max_tokens: int) -> dict:
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    text = next(b.text for b in resp.content if b.type == "text")
    return json.loads(text)


def _paper_block(p: dict, abstract_chars: int | None = None) -> str:
    abstract = p["abstract"] if abstract_chars is None else p["abstract"][:abstract_chars]
    return f'<paper id="{p["id"]}">\nTitle: {p["title"]}\nAbstract: {abstract}\n</paper>'


def _topic_fields(topic: dict, profile: str) -> dict:
    desc = topic.get("description", "").strip()
    return {
        "profile": profile.strip() or "(not given)",
        "name": topic["name"],
        "description": f"Description: {desc}\n" if desc else "",
        "keywords": ", ".join(topic["keywords"]),
    }


def score_papers(client, papers: list[dict], profile: str, topic: dict, cfg: dict) -> dict[str, int]:
    system = SCORE_SYSTEM.format(**_topic_fields(topic, profile))
    batch_size = cfg.get("batch_size", 25)
    wanted = {p["id"] for p in papers}
    scores: dict[str, int] = {}
    for i in range(0, len(papers), batch_size):
        batch = papers[i:i + batch_size]
        try:
            data = _call_json(
                client, cfg.get("score_model", "claude-haiku-5-5"), cfg.get("score_effort", "low"),
                system, "\n\n".join(_paper_block(p) for p in batch), SCORE_SCHEMA, max_tokens=8000,
            )
            for r in data["results"]:
                pid = _normalize_id(r["id"])
                if pid in wanted:
                    scores[pid] = max(0, min(10, int(r["score"])))
        except Exception as e:  # keep going even if one batch fails
            log.warning("[%s] scoring batch %d failed: %s", topic["name"], i // batch_size + 1, e)
    return scores


def write_digest(client, topic: dict, picks: list[dict], related: list[dict], profile: str,
                 cfg: dict) -> tuple[dict[str, tuple[str, str]], list[dict]]:
    """Summaries for the picks and keyword suggestions for tomorrow, in one call per topic."""
    user = ("<picks>\n" + "\n\n".join(_paper_block(p) for p in picks) + "\n</picks>\n\n"
            "<related>\n" + "\n\n".join(_paper_block(p, 600) for p in related) + "\n</related>")
    try:
        data = _call_json(
            client, cfg.get("summary_model", "claude-sonnet-5-6"), cfg.get("summary_effort", "medium"),
            DIGEST_SYSTEM.format(**_topic_fields(topic, profile)), user, DIGEST_SCHEMA, max_tokens=8000,
        )
    except Exception as e:
        log.warning("[%s] summaries failed; using the start of each abstract instead: %s", topic["name"], e)
        return {}, []

    summaries = {_normalize_id(r["id"]): (r["summary_en"].strip(), r["summary_ko"].strip())
                 for r in data.get("summaries", [])}
    have = {k.casefold() for k in topic["keywords"]}
    suggestions = []
    for s in data.get("keyword_suggestions", []):
        kw = re.sub(r"\s+", " ", s["keyword"]).strip()
        if kw and len(kw) <= 60 and kw.casefold() not in have:
            have.add(kw.casefold())
            suggestions.append({"keyword": kw, "reason_en": s["reason_en"].strip(),
                                "reason_ko": s["reason_ko"].strip()})
    return summaries, suggestions[:3]


def select_picks(scored: list[dict], d: dict, exclude: set[str]) -> tuple[list[dict], bool]:
    """Up to max_papers papers at or above min_score. If fewer than min_papers make it, fill with
    runner-ups scoring at least fallback_min_score. Returns (picks, whether runner-ups were used)."""
    pool = [p for p in scored if p["id"] not in exclude]
    picks = [p for p in pool if p["score"] >= d.get("min_score", 7)][: d.get("max_papers", 3)]
    min_papers = d.get("min_papers", 2)
    if len(picks) < min_papers:
        filled = [p for p in pool if p["score"] >= d.get("fallback_min_score", 5)][:min_papers]
        return filled, len(filled) > len(picks)
    return picks, False


# ─────────────────────────────────────────────
# 3. Archive for the homepage
# ─────────────────────────────────────────────
def merge_with_existing(digest: dict) -> dict:
    """A second run on the same day adds its new picks to that day's page instead of replacing it."""
    path = DIGESTS_DIR / f"{digest['date']}.json"
    if not path.exists():
        return digest
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return digest
    by_name = {topic_key(t["name"]): t for t in old.get("topics", [])}
    merged = []
    for t in digest["topics"]:
        prev = by_name.pop(topic_key(t["name"]), None)
        if prev:
            ids = {p["id"] for p in prev.get("papers", [])}
            t = {**t,
                 "papers": prev.get("papers", []) + [p for p in t["papers"] if p["id"] not in ids],
                 "n_scanned": prev.get("n_scanned", 0) + t["n_scanned"],
                 "suggested_keywords": t["suggested_keywords"] or prev.get("suggested_keywords", [])}
        merged.append(t)
    merged += by_name.values()  # topics that were removed since the earlier run
    return {**digest, "topics": merged,
            "n_scanned": sum(t.get("n_scanned", 0) for t in merged),
            "n_papers": sum(len(t.get("papers", [])) for t in merged)}


def write_index() -> None:
    entries = []
    for path in sorted(DIGESTS_DIR.glob("*.json"), reverse=True):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        entries.append({"date": d["date"], "n_papers": d.get("n_papers", 0), "n_scanned": d.get("n_scanned", 0)})
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps({"dates": entries}, indent=1) + "\n", encoding="utf-8")


# ─────────────────────────────────────────────
# 4. Email
# ─────────────────────────────────────────────
SANS = "-apple-system,'Segoe UI','Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR',sans-serif"
SERIF = "Georgia,'Times New Roman',serif"


def _authors_short(authors: list[str], n: int = 3) -> str:
    return ", ".join(authors[:n]) + (" et al." if len(authors) > n else "")


def _strip_html(score: int) -> str:
    cells = "".join(
        f'<td width="7" height="9" style="width:7px;height:9px;font-size:0;line-height:0;'
        f'background:{RAMP[i] if i < score else "#e2e5ea"};">&nbsp;</td>' for i in range(10))
    return ('<table role="presentation" cellpadding="0" cellspacing="2" border="0" '
            f'style="display:inline-table;vertical-align:middle;"><tr>{cells}</tr></table>')


def _bi(en: str, ko: str, size: int = 14, color: str = "#4b5563") -> str:
    """An English line with its Korean translation underneath."""
    return (f'<p style="margin:0;font-size:{size}px;line-height:1.5;color:{color};">{escape(en)}</p>'
            f'<p style="margin:2px 0 0;font-size:{size - 1}px;line-height:1.5;color:#8a919c;">{escape(ko)}</p>')


def build_html(digest: dict, home_url: str | None, repo: str | None) -> str:
    n_topics = len(digest["topics"])
    intro = _bi(
        f"{digest['n_papers']} papers across {n_topics} topics, picked from {digest['n_scanned']} new arXiv papers.",
        f"새 arXiv 논문 {digest['n_scanned']}편을 {n_topics}개 주제로 살펴보고 {digest['n_papers']}편을 골랐어요.")

    sections = []
    for t in digest["topics"]:
        rows = []
        if t.get("error"):
            rows.append(_bi("Could not reach arXiv for this topic today.",
                            "오늘은 이 주제의 논문을 arXiv에서 가져오지 못했어요."))
        elif not t["papers"]:
            rows.append(_bi("No new papers matched this topic today.", "오늘은 이 주제에 맞는 새 논문이 없었어요."))
        elif t.get("used_fallback"):
            rows.append(_bi("Few papers scored highly today, so runner-ups are included.",
                            "오늘은 관련도가 아주 높은 논문이 적어서 차순위 논문도 넣었어요.", size=13))

        for p in t["papers"]:
            ko = (f'<p style="margin:6px 0 0;font-family:{SANS};font-size:14px;line-height:1.7;color:#5b6472;">'
                  f'{escape(p["summary_ko"])}</p>') if p.get("summary_ko") else ""
            rows.append(f"""
          <div style="padding:16px 0;border-top:1px solid #e5e7eb;">
            <div style="font-size:12px;color:#6b7280;">{_strip_html(p['score'])}
              <span style="vertical-align:middle;margin-left:4px;font-weight:600;color:#374151;">{p['score']}/10</span>
              <span style="vertical-align:middle;margin-left:10px;">{escape(', '.join(p['categories'][:3]))}</span>
              <span style="vertical-align:middle;margin-left:10px;">{p['published']}</span>
            </div>
            <a href="{p['url']}" style="display:block;margin-top:6px;font-size:16px;font-weight:600;line-height:1.4;
               color:#1f4fd1;text-decoration:none;">{escape(p['title'])}</a>
            <div style="font-size:13px;color:#6b7280;margin:3px 0 8px;">{escape(_authors_short(p['authors']))}</div>
            <p style="margin:0;font-family:{SERIF};font-size:15px;line-height:1.6;color:#1f2328;">{escape(p['summary_en'])}</p>
            {ko}
            <div style="margin-top:8px;font-size:13px;">
              <a href="{p['url']}" style="color:#1f4fd1;">Abstract</a>&nbsp;&nbsp;
              <a href="{p['pdf']}" style="color:#1f4fd1;">PDF</a>
            </div>
          </div>""")

        if t.get("suggested_keywords"):
            items = []
            for s in t["suggested_keywords"]:
                add = (f' <a href="{escape(keyword_issue_url(repo, t["name"], s["keyword"]))}" '
                       f'style="font-size:12px;color:#1f4fd1;margin-left:6px;">Add / 추가</a>') if repo else ""
                items.append(f"""
            <div style="margin-top:8px;">
              <span style="font-size:14px;font-weight:600;color:#1f2328;">{escape(s['keyword'])}</span>{add}
              {_bi(s['reason_en'], s['reason_ko'], size=13)}
            </div>""")
            rows.append(f"""
          <div style="margin-top:4px;padding:12px 14px;background:#f3f5f8;border-radius:6px;">
            {_bi("Keywords to try tomorrow", "내일 써볼 만한 키워드", size=13, color="#374151")}
            {''.join(items)}
          </div>""")

        sections.append(f"""
        <div style="margin-top:28px;">
          <h2 style="margin:0;font-size:19px;color:#111827;">{escape(t['name'])}</h2>
          <p style="margin:2px 0 10px;font-size:12px;color:#8a919c;">{escape(', '.join(t['keywords']))}</p>
          {''.join(rows)}
        </div>""")

    links = []
    if home_url:
        links.append(f'<a href="{home_url}#{digest["date"]}" style="color:#1f4fd1;">Open on homepage / 홈페이지에서 보기</a>')
        links.append(f'<a href="{home_url}#topics" style="color:#1f4fd1;">Edit topics / 주제 편집</a>')
    links_html = (f'<p style="margin:28px 0 0;font-size:13px;">{"&nbsp;&nbsp;&nbsp;".join(links)}</p>'
                  if links else "")

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"></head>
<body style="margin:0;padding:24px;background:#f6f7f9;font-family:{SANS};">
  <div style="max-width:680px;margin:0 auto;background:#ffffff;padding:24px 26px;border-radius:8px;">
    <h1 style="font-size:21px;margin:0 0 2px;color:#111827;">Today's papers · {digest['date']}</h1>
    <p style="font-size:13px;margin:0 0 14px;color:#8a919c;">오늘의 논문</p>
    {intro}
    {''.join(sections)}
    {links_html}
    <div style="margin-top:24px;">
      {_bi("Relevance and summaries are written by Claude from arXiv abstracts and can be wrong; check the paper.",
           "관련도와 요약은 Claude가 arXiv 초록을 보고 작성해서 틀릴 수 있으니 원문을 확인하세요.", size=12, color="#9ca3af")}
    </div>
  </div>
</body></html>"""


def build_text(digest: dict) -> str:
    lines = [f"Today's papers · {digest['date']}",
             f"{digest['n_papers']} papers from {digest['n_scanned']} new arXiv papers", ""]
    for t in digest["topics"]:
        lines += [f"== {t['name']} ==", ""]
        for p in t["papers"]:
            lines += [f"[{p['score']}/10] {p['title']}", _authors_short(p["authors"]),
                      p["summary_en"], p.get("summary_ko", ""), p["url"], ""]
        if t.get("suggested_keywords"):
            lines.append("Keywords to try tomorrow / 내일 써볼 만한 키워드: "
                         + ", ".join(s["keyword"] for s in t["suggested_keywords"]))
            lines.append("")
    return "\n".join(lines)


def send_email(cfg: dict, subject: str, html: str, text: str) -> None:
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.get("from") or user
    msg["To"] = ", ".join(cfg["to"])
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")

    host = cfg.get("smtp_host", "smtp.gmail.com")
    port = int(cfg.get("smtp_port", 465))
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=60) as s:
            s.login(user, password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=60) as s:
            s.starttls()
            s.login(user, password)
            s.send_message(msg)


# ─────────────────────────────────────────────
# main
# ─────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser(description="arXiv daily paper digest mailer")
    parser.add_argument("--dry-run", action="store_true",
                        help="write digest_preview.html/.json instead of emailing; seen.json and the archive stay unchanged")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv(BASE_DIR / ".env")  # for local runs; on GitHub Actions, Secrets arrive as environment variables
    cfg = load_config()
    topics = load_topics(cfg)
    arxiv_cfg = cfg.get("arxiv") or {}
    claude_cfg = cfg.get("claude") or {}
    digest_cfg = cfg.get("digest") or {}
    profile = cfg.get("research_profile") or ""
    lookback = arxiv_cfg.get("lookback_days", 5)
    cap = arxiv_cfg.get("max_candidates_per_topic", 150)
    now = datetime.now(ZoneInfo(cfg.get("timezone", "America/Chicago")))
    today = now.strftime("%Y-%m-%d")

    seen = load_seen()
    client = anthropic.Anthropic(max_retries=4)  # reads the ANTHROPIC_API_KEY environment variable
    taken = set(seen["sent"])  # a paper is recommended at most once, under the first topic that picks it
    results, scored_keys = [], []
    fetch_failures = total_candidates = total_scored = 0

    for topic in topics:
        key = topic_key(topic["name"])
        res = {"name": topic["name"], "keywords": topic["keywords"], "categories": topic["categories"],
               "n_scanned": 0, "used_fallback": False, "papers": [], "suggested_keywords": []}
        try:
            papers = fetch_arxiv(build_query(topic), lookback, max_total=max(cap * 3, 300))
        except ArxivError as e:
            log.error("[%s] %s", topic["name"], e)
            fetch_failures += 1
            res["error"] = "arxiv"
            results.append(res)
            continue

        candidates = [p for p in papers if f"{key}::{p['id']}" not in seen["scored"] and p["id"] not in seen["sent"]]
        if len(candidates) > cap:
            log.info("[%s] scoring the newest %d of %d candidates (max_candidates_per_topic)",
                     topic["name"], cap, len(candidates))
            candidates = candidates[:cap]
        log.info("[%s] %d papers fetched, %d new to score", topic["name"], len(papers), len(candidates))

        scores = score_papers(client, candidates, profile, topic, claude_cfg) if candidates else {}
        total_candidates += len(candidates)
        total_scored += len(scores)
        scored_keys += [f"{key}::{pid}" for pid in scores]

        scored = sorted(({**p, "score": scores[p["id"]]} for p in candidates if p["id"] in scores),
                        key=lambda p: p["score"], reverse=True)
        picks, used_fallback = select_picks(scored, digest_cfg, taken)
        taken.update(p["id"] for p in picks)
        related = [p for p in scored if p["id"] not in taken and p["score"] >= 5][:10]

        summaries, suggestions = (write_digest(client, topic, picks, related, profile, claude_cfg)
                                  if picks or related else ({}, []))
        for p in picks:
            en, ko = summaries.get(p["id"], (p["abstract"][:300] + "…", ""))
            res["papers"].append({k: p[k] for k in ("id", "title", "authors", "categories", "published",
                                                    "url", "pdf", "score")} | {"summary_en": en, "summary_ko": ko})
        res.update(n_scanned=len(candidates), used_fallback=used_fallback, suggested_keywords=suggestions)
        log.info("[%s] picked %d%s, %d keyword suggestions", topic["name"], len(picks),
                 " (with runner-ups)" if used_fallback else "", len(suggestions))
        results.append(res)

    if fetch_failures == len(topics):
        raise RuntimeError("arXiv could not be reached for any topic. Run the workflow again later; "
                           "if it keeps failing, check the category names in topics.yaml.")
    if total_candidates and not total_scored:
        raise RuntimeError("Claude could not score any papers. Check the ANTHROPIC_API_KEY secret, your API "
                           "credit balance, and the model names in config.yaml.")

    digest = {
        "date": today,
        "generated_at": now.isoformat(timespec="minutes"),
        "n_scanned": sum(t["n_scanned"] for t in results),
        "n_papers": sum(len(t["papers"]) for t in results),
        "topics": results,
    }
    has_content = digest["n_papers"] > 0 or any(t["suggested_keywords"] for t in results)

    hp = homepage_settings(cfg)
    publish_on = os.environ.get("HOMEPAGE_ENABLED", "").lower() == "true" or bool((cfg.get("homepage") or {}).get("url"))
    home_url = hp["url"] if hp and publish_on else None
    repo = os.environ.get("GITHUB_REPOSITORY") or None

    if digest["n_papers"] or digest_cfg.get("send_when_empty", False):
        subject = f"[Paper digest] {today} · {digest['n_papers']} papers"
        html = build_html(digest, home_url, repo)
        if args.dry_run:
            PREVIEW_HTML.write_text(html, encoding="utf-8")
            log.info("Preview saved: %s", PREVIEW_HTML)
        else:
            send_email(cfg["email"], subject, html, build_text(digest))
            log.info("Email sent to %s", ", ".join(cfg["email"]["to"]))
    else:
        log.info("Nothing to recommend today, so no email was sent.")

    if args.dry_run:
        PREVIEW_JSON.write_text(json.dumps(digest, ensure_ascii=False, indent=1), encoding="utf-8")
        return

    if has_content:
        DIGESTS_DIR.mkdir(parents=True, exist_ok=True)
        digest = merge_with_existing(digest)
        (DIGESTS_DIR / f"{today}.json").write_text(json.dumps(digest, ensure_ascii=False, indent=1) + "\n",
                                                   encoding="utf-8")
    write_index()

    # Only successfully scored papers are recorded, so failed batches are retried on the next run
    for k in scored_keys:
        seen["scored"][k] = today
    for t in results:
        for p in t["papers"]:
            seen["sent"][p["id"]] = today
    save_seen(seen)


if __name__ == "__main__":
    main()
