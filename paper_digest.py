#!/usr/bin/env python3
"""
arXiv daily paper digest mailer

Fetches newly announced arXiv papers each day, then
  Stage 1: Claude Haiku scores every paper against the research profile and keywords
  Stage 2: Claude Sonnet writes Korean summaries for the top 2-3 picks only
and emails the result. Designed to run daily on GitHub Actions.

Usage:
    python paper_digest.py            # run and send the email
    python paper_digest.py --dry-run  # write digest_preview.html instead of emailing (for testing)
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import logging
import os
import re
import smtplib
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import make_msgid
from html import escape
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import anthropic
import feedparser
import requests
import yaml
from bs4 import BeautifulSoup
from PIL import Image
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.yaml"
SEEN_PATH = BASE_DIR / "seen.json"
PREVIEW_PATH = BASE_DIR / "digest_preview.html"
ARXIV_API = "https://export.arxiv.org/api/query"
ARXIV_HTML = "https://arxiv.org/html/"
HTTP_HEADERS = {"User-Agent": "paper-digest/1.0 (personal use)"}
SEEN_RETENTION_DAYS = 30

log = logging.getLogger("paper_digest")


# ─────────────────────────────────────────────
# Config / state
# ─────────────────────────────────────────────
def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_seen() -> dict[str, str]:
    """Map of already-scored paper ID -> date scored. Prevents scoring or sending the same paper twice."""
    if not SEEN_PATH.exists():
        return {}
    try:
        return json.loads(SEEN_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        log.warning("seen.json이 손상되어 새로 시작합니다.")
        return {}


def save_seen(seen: dict[str, str]) -> None:
    cutoff = (datetime.now() - timedelta(days=SEEN_RETENTION_DAYS)).strftime("%Y-%m-%d")
    pruned = {k: v for k, v in seen.items() if v >= cutoff}
    tmp = SEEN_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(pruned, indent=0), encoding="utf-8")
    tmp.replace(SEEN_PATH)


# ─────────────────────────────────────────────
# 1. Fetch papers from arXiv
# ─────────────────────────────────────────────
def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _normalize_id(raw: str) -> str:
    """'http://arxiv.org/abs/2401.12345v2' → '2401.12345'"""
    return re.sub(r"v\d+$", "", raw.split("/abs/")[-1].strip())


def _query_arxiv(params: dict, retries: int = 3):
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(
                ARXIV_API,
                params=params,
                timeout=60,
                headers={"User-Agent": "paper-digest/1.0 (personal use)"},
            )
            resp.raise_for_status()
            feed = feedparser.parse(resp.text)
            # The arXiv API occasionally returns an empty page transiently, so retry if the first page is empty
            if feed.entries or params["start"] > 0:
                return feed
            log.warning("arXiv가 빈 결과를 반환 (시도 %d/%d)", attempt, retries)
        except requests.RequestException as e:
            log.warning("arXiv 요청 실패 (시도 %d/%d): %s", attempt, retries, e)
        time.sleep(5 * attempt)
    raise RuntimeError(
        "arXiv에서 논문을 가져오지 못했습니다. 네트워크와 config.yaml의 카테고리 이름을 확인하세요."
    )


def fetch_arxiv(categories: list[str], lookback_days: int,
                page_size: int = 200, max_total: int = 2000) -> list[dict]:
    query = " OR ".join(f"cat:{c}" for c in categories)
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    papers: list[dict] = []
    start = 0

    while start < max_total:
        feed = _query_arxiv({
            "search_query": query,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "start": start,
            "max_results": page_size,
        })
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
                "vid": e.id.split("/abs/")[-1].strip(),   # versioned ID, e.g. 2612.01234v1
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
        time.sleep(3)  # arXiv API terms of use: wait 3 seconds between consecutive requests

    log.info("arXiv에서 최근 %d일 논문 %d편 수집", lookback_days, len(papers))
    return papers


def keyword_filter(papers: list[dict], keywords: list[str]) -> list[dict]:
    if not keywords:
        return papers
    kws = [k.lower() for k in keywords]
    kept = [p for p in papers if any(k in f"{p['title']} {p['abstract']}".lower() for k in kws)]
    log.info("키워드 필터: %d편 → %d편", len(papers), len(kept))
    return kept


# ─────────────────────────────────────────────
# 2. Relevance scoring with Claude (stage 1) + summaries for top picks (stage 2)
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

SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "summary_ko": {"type": "string"},
                    "summary_en": {"type": "string"},
                    "figures": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "number": {"type": "integer"},
                                "caption_ko": {"type": "string"},
                            },
                            "required": ["number", "caption_ko"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["id", "summary_ko", "summary_en", "figures"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["results"],
    "additionalProperties": False,
}

SCORE_SYSTEM = """너는 한 연구자의 논문 큐레이터다. 아래 연구 프로필과 핵심 키워드를 가진 연구자에게
오늘 arXiv에 올라온 각 논문이 얼마나 읽을 가치가 있는지 평가한다.

<research_profile>
{profile}
</research_profile>

<keywords>
{keywords}
</keywords>

입력된 모든 논문에 대해 빠짐없이 id(입력 그대로)와 score(0~10 정수)를 출력한다.
    10   = 연구 주제와 정확히 겹쳐서 반드시 읽어야 함
    7~9  = 직접 관련 있고, 연구에 바로 쓸 수 있는 방법·결과·데이터가 있음
    4~6  = 같은 큰 분야지만 간접적으로만 관련
    0~3  = 거의 무관
핵심 키워드가 다루는 개념을 실제로 연구한 논문은 점수를 높인다. 단어만 스치듯 등장하면 가점하지 않는다.
프로필에 관심 없다고 적힌 주제는 낮게 준다. 제목의 유행어보다 초록의 실제 내용으로 판단한다."""

SUMMARY_SYSTEM = """너는 한 연구자의 논문 큐레이터다. 아래 연구 프로필을 가진 연구자에게 보낼
오늘의 추천 논문 요약을 쓴다.

<research_profile>
{profile}
</research_profile>

각 논문마다 두 가지를 쓴다.
- summary_ko: 한국어 2~3문장. (1) 이 논문이 무엇을 했고 무엇을 발견했는지,
  (2) 이 연구자의 연구에 어떻게 도움이 되는지. 전문 용어는 영어 그대로 써도 된다.
- summary_en: 연구자의 공개 웹사이트에 올라갈 영어 1~2문장. 논문의 핵심 결과와
  왜 주목할 만한지를 담백하게 쓴다. "I", "my research" 같은 1인칭 표현은 쓰지 않는다.
- figures: 논문에 <figures> 목록이 있으면, 이 논문의 핵심 결과를 가장 잘 보여주는 그림을
  최대 {max_figures}개 고른다. 핵심 데이터와 결과를 보여주는 그림을 우선하고, 장치 모식도나
  개념도는 결과를 이해하는 데 꼭 필요할 때만 고른다. 각 그림마다 number(그림 번호)와
  caption_ko(그 그림이 무엇을 보여주는지 캡션에 근거한 한국어 한 문장)를 쓴다.
  <figures> 목록이 없거나 고를 그림이 0개로 지정되면 빈 배열로 둔다.
초록과 캡션에 없는 내용은 지어내지 않는다. 수식이 필요하면 $...$ LaTeX로 쓴다."""


def _call_json(client, model: str, effort: str, system: str, user: str, schema: dict,
               max_tokens: int) -> list[dict]:
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    text = next(b.text for b in resp.content if b.type == "text")
    return json.loads(text)["results"]


def _paper_block(p: dict) -> str:
    return f'<paper id="{p["id"]}">\n제목: {p["title"]}\n초록: {p["abstract"]}\n</paper>'


def score_papers(client, papers: list[dict], profile: str, keywords: list[str], cfg: dict) -> dict[str, int]:
    system = SCORE_SYSTEM.format(
        profile=profile.strip(),
        keywords=", ".join(keywords) if keywords else "(지정 안 함)",
    )
    batch_size = cfg.get("batch_size", 25)
    scores: dict[str, int] = {}
    for i in range(0, len(papers), batch_size):
        batch = papers[i:i + batch_size]
        try:
            rows = _call_json(
                client, cfg.get("score_model", "claude-haiku-5-5"), cfg.get("score_effort", "low"),
                system, "\n\n".join(_paper_block(p) for p in batch), SCORE_SCHEMA, max_tokens=8000,
            )
            for r in rows:
                scores[_normalize_id(r["id"])] = int(r["score"])
        except Exception as e:  # keep going even if one batch fails
            log.warning("배치 %d 평가 실패: %s", i // batch_size + 1, e)
        log.info("평가 진행: %d/%d", min(i + batch_size, len(papers)), len(papers))
    return scores


def _summary_block(p: dict) -> str:
    """Paper block for stage 2: title, abstract, and the figure captions (if any)."""
    block = f'<paper id="{p["id"]}">\n제목: {p["title"]}\n초록: {p["abstract"]}\n'
    cands = p.get("figure_candidates") or []
    if cands:
        caps = "\n".join(f"Figure {c['number']}: {c['caption'][:500]}" for c in cands)
        block += f"<figures>\n{caps}\n</figures>\n"
    return block + "</paper>"


def summarize_papers(client, picks: list[dict], profile: str, cfg: dict,
                     max_figures: int = 2) -> dict[str, dict]:
    """Returns paper ID -> {"ko": Korean summary, "en": English summary,
    "figures": [{"number": int, "caption_ko": str}, ...]}."""
    if not picks:
        return {}
    try:
        rows = _call_json(
            client, cfg.get("summary_model", "claude-sonnet-5-6"), cfg.get("summary_effort", "medium"),
            SUMMARY_SYSTEM.format(profile=profile.strip(), max_figures=max_figures),
            "\n\n".join(_summary_block(p) for p in picks), SUMMARY_SCHEMA, max_tokens=8000,
        )
        return {
            _normalize_id(r["id"]): {
                "ko": r["summary_ko"].strip(),
                "en": r["summary_en"].strip(),
                "figures": r.get("figures", [])[:max_figures],
            }
            for r in rows
        }
    except Exception as e:
        log.warning("요약 실패, 초록 앞부분으로 대신합니다: %s", e)
        return {}


def select_picks(papers: list[dict], scores: dict[str, int], d: dict) -> tuple[list[dict], bool]:
    """Pick up to max_papers papers by score. If fewer than min_papers reach min_score,
    fill with runner-up papers scoring at least fallback_min_score.
    Returns (picks, whether runner-ups were used)."""
    scored = sorted(
        ({**p, "score": scores[p["id"]]} for p in papers if p["id"] in scores),
        key=lambda p: p["score"], reverse=True,
    )
    min_score = d.get("min_score", 7)
    picks = [p for p in scored if p["score"] >= min_score][: d.get("max_papers", 3)]
    min_papers = d.get("min_papers", 2)
    if len(picks) < min_papers:
        filled = [p for p in scored if p["score"] >= d.get("fallback_min_score", 5)][:min_papers]
        return filled, len(filled) > len(picks)
    return picks, False


# ─────────────────────────────────────────────
# Figures: taken from the paper's arXiv HTML version (not every paper has one)
# ─────────────────────────────────────────────
RASTER_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp")


def fetch_figure_candidates(p: dict, limit: int = 10) -> list[dict]:
    """Return the paper's top-level figures as [{"number", "caption", "srcs"}].

    Reads https://arxiv.org/html/<id>. Returns [] if the HTML version doesn't exist
    (PDF-only submissions or failed conversions) or anything goes wrong."""
    try:
        resp = requests.get(ARXIV_HTML + p.get("vid", p["id"]), timeout=30, headers=HTTP_HEADERS)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        # Relative image paths can resolve against the page URL as a file or as a folder,
        # depending on how arXiv serves the page; keep both candidates and try them in order.
        base_tag = soup.find("base", href=True)
        bases = [urljoin(resp.url, base_tag["href"])] if base_tag else []
        bases += [resp.url, resp.url.rstrip("/") + "/"]

        figures, seq = [], 0
        for fig in soup.select("figure.ltx_figure"):
            if fig.find_parent("figure", class_="ltx_figure"):
                continue  # sub-panel of a larger figure; handled with its parent
            seq += 1
            # The figure's own caption is its direct child; sub-panels have their own captions inside
            cap_el = fig.find("figcaption", recursive=False) or (fig.find_all("figcaption") or [None])[-1]
            number = seq
            caption = ""
            if cap_el is not None:
                tag = cap_el.find(class_="ltx_tag")
                if tag:
                    m = re.search(r"\d+", tag.get_text())
                    if m:
                        number = int(m.group())
                    tag.extract()
                caption = _clean(cap_el.get_text(" "))

            srcs = []
            for el in fig.find_all(["img", "object"]):
                link = el.get("src") if el.name == "img" else el.get("data")
                if not link:
                    continue
                low = link.lower().split("?")[0]
                if low.endswith(RASTER_EXT) or low.endswith(".svg"):
                    srcs.append(list(dict.fromkeys(urljoin(b, link) for b in bases)))
            if srcs:
                figures.append({"number": number, "caption": caption, "srcs": srcs[:6]})
            if len(figures) >= limit:
                break
        return figures
    except Exception as e:
        log.warning("Could not read figures for %s: %s", p["id"], e)
        return []


def _open_image(urls: list[str]):
    """Download one image (PNG/JPG/SVG) from the first working URL and return it
    as an RGB PIL image on a white background, or None."""
    resp = None
    for url in urls:
        try:
            resp = requests.get(url, timeout=30, headers=HTTP_HEADERS)
            if resp.status_code == 200 and resp.content:
                break
        except requests.RequestException:
            pass
        resp = None
    if resp is None:
        log.warning("Could not download figure image: %s", urls[0])
        return None
    try:
        data = resp.content
        if url.lower().split("?")[0].endswith(".svg") or b"<svg" in data[:1000]:
            import cairosvg  # needs the system cairo library; SVG figures are skipped without it
            data = cairosvg.svg2png(bytestring=data, output_width=1600)
        im = Image.open(io.BytesIO(data))
        im.load()
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.getchannel("A"))
            return bg
        return im.convert("RGB")
    except Exception as e:
        log.warning("Could not load figure image %s: %s", url, e)
        return None


def _compose(images: list, max_width: int):
    """Arrange sub-panels in a grid (up to 3 per row) and scale to max_width."""
    if len(images) == 1:
        im = images[0]
    else:
        cols = min(3, len(images))
        cell_w = max_width // cols
        scaled = [i.resize((cell_w, max(1, round(i.height * cell_w / i.width))), Image.LANCZOS) for i in images]
        rows = [scaled[k:k + cols] for k in range(0, len(scaled), cols)]
        heights = [max(i.height for i in r) for r in rows]
        im = Image.new("RGB", (cell_w * cols, sum(heights)), "white")
        y = 0
        for r, h in zip(rows, heights):
            for c, cell in enumerate(r):
                im.paste(cell, (c * cell_w, y + (h - cell.height) // 2))
            y += h
    if im.width > max_width:
        im = im.resize((max_width, round(im.height * max_width / im.width)), Image.LANCZOS)
    return im


def _encode(im) -> tuple[bytes, str]:
    """PNG keeps plot lines and text sharp; fall back to JPEG for large photo-like figures."""
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    if buf.tell() <= 700_000:
        return buf.getvalue(), "png"
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85, optimize=True)
    return buf.getvalue(), "jpeg"


def render_figures(p: dict, chosen: list[dict], max_width: int) -> list[dict]:
    """Download and prepare the chosen figures for inline embedding in the email."""
    by_number = {c["number"]: c for c in p.get("figure_candidates", [])}
    out = []
    for ch in chosen:
        cand = by_number.get(ch.get("number"))
        if not cand:
            continue
        images = [im for im in (_open_image(u) for u in cand["srcs"]) if im is not None]
        if not images:
            continue
        data, subtype = _encode(_compose(images, max_width))
        out.append({
            "number": cand["number"],
            "caption_ko": (ch.get("caption_ko") or "").strip(),
            "caption": cand["caption"],
            "data": data,
            "subtype": subtype,
            "cid": make_msgid(domain="paper-digest")[1:-1],
        })
    return out


# ─────────────────────────────────────────────
# 3. Publish picks to the personal website (GitHub Pages)
# ─────────────────────────────────────────────
def update_website(picks: list[dict], n_scanned: int, date_str: str,
                   categories: list[str], web_cfg: dict) -> bool:
    """Prepend today's picks to the website's JSON data file.

    The workflow checks out the website repository into ./site before this runs.
    If that checkout is missing (no SITE_TOKEN, expired token, ...), skip quietly
    so the email still goes out."""
    data_path = BASE_DIR / web_cfg.get("data_file", "site/_data/daily_papers.json")
    site_root = data_path.parent.parent
    if not site_root.exists():
        log.warning("Website checkout not found at %s; skipping website update", site_root)
        return False

    try:
        days = json.loads(data_path.read_text(encoding="utf-8"))
        if not isinstance(days, list):
            days = []
    except (FileNotFoundError, json.JSONDecodeError):
        days = []

    lang = web_cfg.get("summary_language", "en")
    entry = {
        "date": date_str,
        "scanned": n_scanned,
        "categories": categories,
        "papers": [
            {
                "id": p["id"],
                "title": p["title"],
                "authors": p["authors"],
                "categories": p["categories"],
                "url": p["url"],
                "pdf": p["pdf"],
                "summary": p["summary_en"] if lang == "en" else p["summary"],
            }
            for p in picks
        ],
    }
    # Re-running on the same day replaces that day's entry instead of duplicating it
    days = [d for d in days if d.get("date") != date_str]
    days.append(entry)
    days.sort(key=lambda d: d.get("date", ""), reverse=True)
    days = days[: web_cfg.get("keep_days", 120)]

    data_path.parent.mkdir(parents=True, exist_ok=True)
    data_path.write_text(json.dumps(days, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log.info("Website data updated: %s (%d days kept)", data_path, len(days))
    return True


# ─────────────────────────────────────────────
# 4. Build and send the email
# ─────────────────────────────────────────────
def _authors_short(authors: list[str], n: int = 3) -> str:
    return ", ".join(authors[:n]) + (" 외" if len(authors) > n else "")


def _figure_html(f: dict, inline: bool) -> str:
    if inline:
        src = f"cid:{f['cid']}"
    else:  # dry-run preview: embed the image directly in the HTML file
        src = f"data:image/{f['subtype']};base64,{base64.b64encode(f['data']).decode()}"
    caption = f["caption_ko"] or f["caption"][:200]
    return f"""
          <div style="margin:14px 0 12px;">
            <img src="{src}" alt="Figure {f['number']}" width="590"
                 style="display:block;width:100%;max-width:590px;height:auto;border:1px solid #e5e7eb;border-radius:6px;">
            <p style="font-size:12px;line-height:1.55;color:#4b5563;margin:6px 0 0;">
              <b style="color:#111827;">Fig. {f['number']}</b> {escape(caption)}</p>
          </div>"""


def build_html(picks: list[dict], n_scanned: int, date_str: str, used_fallback: bool,
               inline_images: bool = True) -> str:
    if not picks:
        intro = f"새 논문 {n_scanned}편을 확인했지만 추천할 만한 논문이 없었어요."
    elif used_fallback:
        intro = (f"새 논문 {n_scanned}편 중 {len(picks)}편을 골랐어요. "
                 "오늘은 관련도가 아주 높은 논문이 적어서 차순위 논문도 포함했어요.")
    else:
        intro = f"새 논문 {n_scanned}편 중 가장 관련 있는 {len(picks)}편을 골랐어요."

    cards = []
    for p in picks:
        cards.append(f"""
        <div style="margin:0 0 20px;padding:16px 18px;border:1px solid #e5e7eb;border-radius:10px;">
          <div style="font-size:12px;color:#6b7280;margin-bottom:6px;">
            <span style="display:inline-block;background:#eef2ff;color:#3730a3;font-weight:600;
                         padding:2px 8px;border-radius:999px;margin-right:6px;">관련도 {p['score']}/10</span>
            {escape(', '.join(p['categories'][:3]))} · {p['published']}
          </div>
          <a href="{p['url']}" style="font-size:16px;font-weight:600;color:#1d4ed8;
             text-decoration:none;line-height:1.4;">{escape(p['title'])}</a>
          <div style="font-size:13px;color:#4b5563;margin:4px 0 10px;">{escape(_authors_short(p['authors']))}</div>
          <p style="font-size:14px;line-height:1.65;color:#111827;margin:0 0 10px;">{escape(p['summary'])}</p>
          {''.join(_figure_html(f, inline_images) for f in p.get('figures', []))}
          {'<p style="font-size:12px;color:#9ca3af;margin:0 0 10px;">그림을 가져오지 못했어요. PDF에서 확인하세요.</p>' if p.get('figures_missing') else ''}
          <a href="{p['url']}" style="font-size:13px;color:#1d4ed8;">초록</a>
          <span style="color:#9ca3af;"> · </span>
          <a href="{p['pdf']}" style="font-size:13px;color:#1d4ed8;">PDF</a>
        </div>""")

    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"></head>
<body style="margin:0;padding:24px;background:#f9fafb;font-family:-apple-system,'Apple SD Gothic Neo',
             'Malgun Gothic','Noto Sans KR',sans-serif;">
  <div style="max-width:680px;margin:0 auto;background:#ffffff;padding:24px;border-radius:12px;">
    <h1 style="font-size:20px;margin:0 0 6px;color:#111827;">오늘의 논문 · {date_str}</h1>
    <p style="font-size:14px;color:#4b5563;margin:0 0 22px;">{intro}</p>
    {''.join(cards)}
    <p style="font-size:12px;color:#9ca3af;margin-top:24px;">
      arXiv 데이터 기반 · Claude가 관련도를 평가하고 요약했어요. 요약은 틀릴 수 있으니 원문을 확인하세요.
    </p>
  </div>
</body></html>"""


def build_text(picks: list[dict], n_scanned: int, date_str: str) -> str:
    lines = [f"오늘의 논문 · {date_str}", f"새 논문 {n_scanned}편 중 {len(picks)}편 추천", ""]
    for p in picks:
        lines += [f"[{p['score']}/10] {p['title']}", _authors_short(p["authors"]), p["summary"]]
        lines += [f"  Fig. {f['number']}: {f['caption_ko'] or f['caption'][:200]}" for f in p.get("figures", [])]
        lines += [p["url"], ""]
    return "\n".join(lines)


def send_email(cfg: dict, subject: str, html: str, text: str, images: list[dict] | None = None) -> None:
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.get("from") or user
    msg["To"] = ", ".join(cfg["to"])
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    # Attach figures to the HTML part so they display inline (referenced as cid:...)
    html_part = msg.get_payload()[1]
    for img in images or []:
        html_part.add_related(img["data"], maintype="image", subtype=img["subtype"],
                              cid=f"<{img['cid']}>", disposition="inline")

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
                        help="write digest_preview.html instead of emailing, and do not update seen.json")
    parser.add_argument("--ignore-seen", action="store_true",
                        help="re-score papers even if they were scored before (useful after editing the profile)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv(BASE_DIR / ".env")  # for local runs; on GitHub Actions, Secrets arrive as environment variables
    cfg = load_config()
    arxiv_cfg = cfg["arxiv"]
    claude_cfg = cfg.get("claude", {})
    digest_cfg = cfg.get("digest", {})
    keywords = arxiv_cfg.get("keywords") or []
    today = datetime.now(ZoneInfo(cfg.get("timezone", "America/Chicago"))).strftime("%Y-%m-%d")

    # 1. Fetch -> drop already-seen papers -> (optional) keyword prefilter -> cap the count
    seen = load_seen()
    papers = fetch_arxiv(arxiv_cfg["categories"], arxiv_cfg.get("lookback_days", 5))
    candidates = papers if args.ignore_seen else [p for p in papers if p["id"] not in seen]
    if arxiv_cfg.get("keyword_prefilter", False):
        candidates = keyword_filter(candidates, keywords)
    max_candidates = arxiv_cfg.get("max_candidates", 400)
    if len(candidates) > max_candidates:
        log.warning("후보 %d편 중 최신 %d편만 평가합니다 (max_candidates)", len(candidates), max_candidates)
        candidates = candidates[:max_candidates]
    log.info("새로 평가할 논문 %d편", len(candidates))

    # 2. Score -> select -> summarize
    client = anthropic.Anthropic(max_retries=4)  # reads the ANTHROPIC_API_KEY environment variable
    scores = score_papers(client, candidates, cfg["research_profile"], keywords, claude_cfg) if candidates else {}
    picks, used_fallback = select_picks(candidates, scores, digest_cfg)
    fig_cfg = cfg.get("figures", {})
    figures_on = fig_cfg.get("enabled", True)
    per_paper = fig_cfg.get("per_paper", 2) if figures_on else 0
    if figures_on:
        for i, p in enumerate(picks):
            if i:
                time.sleep(1)  # be gentle with arxiv.org
            p["figure_candidates"] = fetch_figure_candidates(p)
            log.info("Figures found for %s: %d", p["id"], len(p["figure_candidates"]))
    summaries = summarize_papers(client, picks, cfg["research_profile"], claude_cfg, per_paper)
    for p in picks:
        fallback = p["abstract"][:300] + "…"
        s = summaries.get(p["id"], {})
        p["summary"] = s.get("ko") or fallback
        p["summary_en"] = s.get("en") or fallback
        if figures_on:
            chosen = s.get("figures") or [{"number": c["number"], "caption_ko": ""}
                                          for c in p.get("figure_candidates", [])[:1]]
            p["figures"] = render_figures(p, chosen, int(fig_cfg.get("max_width", 1200)))
            p["figures_missing"] = not p["figures"]
    log.info("선정된 논문 %d편%s", len(picks), " (차순위 포함)" if used_fallback else "")

    # 3. Website (skipped in dry-run mode and on days with no picks)
    web_cfg = cfg.get("website", {})
    if web_cfg.get("enabled", False) and picks and not args.dry_run:
        update_website(picks, len(candidates), today, arxiv_cfg["categories"], web_cfg)

    # 4. Email
    if picks or digest_cfg.get("send_when_empty", False):
        subject = f"[논문 추천] {today} · {len(picks)}편"
        html = build_html(picks, len(candidates), today, used_fallback, inline_images=not args.dry_run)
        text = build_text(picks, len(candidates), today)
        if args.dry_run:
            PREVIEW_PATH.write_text(html, encoding="utf-8")
            log.info("미리보기 저장: %s", PREVIEW_PATH)
        else:
            send_email(cfg["email"], subject, html, text,
                       images=[f for p in picks for f in p.get("figures", [])])
            log.info("메일 발송 완료 → %s", ", ".join(cfg["email"]["to"]))
    else:
        log.info("추천할 논문이 없어 메일을 보내지 않습니다.")

    # Record only successfully scored papers (failed batches get retried on the next run)
    if not args.dry_run:
        for p in candidates:
            if p["id"] in scores:
                seen[p["id"]] = today
        save_seen(seen)


if __name__ == "__main__":
    main()
