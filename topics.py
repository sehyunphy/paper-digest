#!/usr/bin/env python3
"""
Topic settings for the paper digest, shared by paper_digest.py and the GitHub Actions workflows.

    python topics.py apply --result FILE           apply a topic change request from the ISSUE_BODY env var
    python topics.py homepage                      print homepage settings in $GITHUB_OUTPUT format
    python topics.py build-site OUT [--root ROOT]  assemble the homepage files into OUT
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlencode

import yaml

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.yaml"
TOPICS_PATH = BASE_DIR / "topics.yaml"
SITE_DIR = BASE_DIR / "site"
SITE_DATA_DIR = SITE_DIR / "data"

MAX_TOPICS = 12
MAX_KEYWORDS = 25
MAX_CATEGORIES = 8
MAX_NAME = 60
MAX_KEYWORD = 80
MAX_DESCRIPTION = 1500
CATEGORY_RE = re.compile(
    r"^[a-z]+(-[a-z]+)?(\.[A-Za-z]+(-[A-Za-z]+)?)?$"
)  # cond-mat.str-el, quant-ph, cs.CL
ISSUE_PREFIX = "[topics]"

TOPICS_HEADER = "# Daily keyword settings. Count defaults to 3. A paused term stays off until resumed.\n"


class TopicError(ValueError):
    """A topic change request or a topics.yaml entry is invalid."""


# ─────────────────────────────────────────────
# Loading and validation
# ─────────────────────────────────────────────
def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def topic_key(name: str) -> str:
    return re.sub(r"\s+", " ", str(name)).strip().casefold()


def _as_list(value, field: str, name: str) -> list:
    if value is None:
        return []
    if isinstance(value, str):
        return re.split(r"[,\n]", value)
    if not isinstance(value, list):
        raise TopicError(f'{name}: "{field}" must be a list.')
    return value


def _clean_terms(
    values: list, field: str, name: str, max_items: int, max_len: int
) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for v in values:
        if not isinstance(v, (str, int, float)):
            raise TopicError(f'{name}: every item in "{field}" must be text.')
        term = re.sub(r"\s+", " ", str(v)).strip()
        if not term or term.casefold() in seen:
            continue
        if len(term) > max_len:
            raise TopicError(
                f'{name}: "{term[:30]}..." is longer than {max_len} characters.'
            )
        seen.add(term.casefold())
        out.append(term)
    if len(out) > max_items:
        raise TopicError(f"{name}: use at most {max_items} {field}.")
    return out


def validate_topic(raw) -> dict:
    if not isinstance(raw, dict):
        raise TopicError("Each topic needs a name and keywords.")
    name = re.sub(r"\s+", " ", str(raw.get("name") or "")).strip()
    if not name:
        raise TopicError("Every topic needs a name.")
    if len(name) > MAX_NAME:
        raise TopicError(
            f'Topic name "{name[:30]}..." is longer than {MAX_NAME} characters.'
        )

    keywords = _clean_terms(
        _as_list(raw.get("keywords"), "keywords", name),
        "keywords",
        name,
        MAX_KEYWORDS,
        MAX_KEYWORD,
    )
    if not keywords:
        raise TopicError(f"{name}: add at least one keyword.")

    categories = _clean_terms(
        _as_list(raw.get("categories"), "categories", name),
        "categories",
        name,
        MAX_CATEGORIES,
        40,
    )
    bad = [c for c in categories if not CATEGORY_RE.match(c)]
    if bad:
        raise TopicError(
            f"{name}: {', '.join(bad)} is not an arXiv category code "
            "(examples: cond-mat.str-el, quant-ph, cs.CL)."
        )

    description = str(raw.get("description") or "").strip()
    if len(description) > MAX_DESCRIPTION:
        raise TopicError(
            f"{name}: the description is longer than {MAX_DESCRIPTION} characters."
        )

    prefilter = raw.get("prefilter", True)
    if not isinstance(prefilter, bool):
        raise TopicError(f"{name}: prefilter must be true or false.")

    topic = {"name": name}
    if description:
        topic["description"] = description
    settings = raw.get("settings", {})
    if not isinstance(settings, dict):
        raise TopicError("Invalid settings")
    topic["settings"] = {}
    for kw in keywords:
        opt = settings.get(kw, {})
        if not isinstance(opt, dict):
            raise TopicError("Invalid keyword options")
        n, paused = opt.get("count", 3), opt.get("paused", False)
        if type(n) is not int or not 1 <= n <= 10 or type(paused) is not bool:
            raise TopicError("Choose 1–10 papers and a boolean pause state.")
        topic["settings"][kw] = {"count": n, "paused": paused}
    topic["keywords"] = keywords
    topic["categories"] = categories
    if not prefilter:
        topic["prefilter"] = False
    return topic


def validate_topics(raw) -> list[dict]:
    if not isinstance(raw, list) or not raw:
        raise TopicError("Add at least one topic.")
    if len(raw) > MAX_TOPICS:
        raise TopicError(f"Use at most {MAX_TOPICS} topics.")
    topics: list[dict] = []
    names: set[str] = set()
    for item in raw:
        topic = validate_topic(item)
        key = topic_key(topic["name"])
        if key in names:
            raise TopicError(
                f'Two topics are named "{topic["name"]}". Give each topic its own name.'
            )
        names.add(key)
        topics.append(topic)
    return topics


def default_categories(cfg: dict) -> list[str]:
    return list(
        (cfg.get("arxiv") or {}).get("categories") or ["cs.CL", "cs.LG", "cs.AI"]
    )


def load_topics(cfg: dict) -> list[dict]:
    """Topics from topics.yaml. Without that file, falls back to one topic built from config.yaml."""
    if TOPICS_PATH.exists():
        data = yaml.safe_load(TOPICS_PATH.read_text(encoding="utf-8")) or {}
        topics = validate_topics(data.get("topics"))
    else:
        arxiv = cfg.get("arxiv") or {}
        topics = [
            validate_topic(
                {
                    "name": "Main",
                    "keywords": arxiv.get("keywords") or ["research"],
                    "categories": default_categories(cfg),
                    "prefilter": bool(arxiv.get("keyword_prefilter", False)),
                }
            )
        ]
    for t in topics:
        if not t["categories"]:
            t["categories"] = default_categories(cfg)
    return topics


class _Dumper(yaml.SafeDumper):
    def increase_indent(
        self, flow=False, indentless=False
    ):  # indent list items under their key
        return super().increase_indent(flow, False)


def _str_representer(dumper, s):
    return dumper.represent_scalar(
        "tag:yaml.org,2002:str", s, style="|" if "\n" in s else None
    )


_Dumper.add_representer(str, _str_representer)


def save_topics(topics: list[dict]) -> None:
    body = yaml.dump(
        {"topics": topics},
        Dumper=_Dumper,
        allow_unicode=True,
        sort_keys=False,
        width=100,
        default_flow_style=False,
    )
    tmp = TOPICS_PATH.with_suffix(".tmp")
    tmp.write_text(TOPICS_HEADER + "\n" + body, encoding="utf-8")
    tmp.replace(TOPICS_PATH)


# ─────────────────────────────────────────────
# Topic change requests (GitHub issues opened from the email or the homepage)
# ─────────────────────────────────────────────
def issue_url(repo: str, title: str, request: dict) -> str:
    body = (
        "Select **Create** to apply this change. It takes effect from the next digest.\n"
        "```json\n" + json.dumps(request, ensure_ascii=False, indent=2) + "\n```\n"
    )
    return f"https://github.com/{repo}/issues/new?" + urlencode(
        {"title": title, "body": body}
    )


def keyword_issue_url(repo: str, topic_name: str, keyword: str) -> str:
    return issue_url(
        repo,
        f'{ISSUE_PREFIX} Add "{keyword}" to {topic_name}',
        {"action": "add_keywords", "topic": topic_name, "keywords": [keyword]},
    )


def extract_request(body: str) -> dict:
    m = re.search(
        r"```[ \t]*(?:json|ya?ml)?[ \t]*\r?\n(.*?)```", body or "", re.S | re.I
    )
    text = m.group(1) if m else (body or "")
    try:
        data = yaml.safe_load(text)  # JSON is valid YAML, so this reads both
    except yaml.YAMLError as e:
        raise TopicError(
            f"The request block is not valid JSON or YAML ({e})."
        ) from None
    if not isinstance(data, dict) or "action" not in data:
        raise TopicError(
            "This issue has no topic request. Open it from the homepage Topics tab "
            "or from a keyword link in the email."
        )
    return data


def suggest_categories(topic: dict, cfg: dict) -> list[str]:
    """Ask Claude which arXiv categories fit a topic that was saved without any."""
    try:
        import anthropic

        client = anthropic.Anthropic(max_retries=3)
        resp = client.messages.create(
            model=(cfg.get("claude") or {}).get("score_model", "claude-sonnet-4-6"),
            max_tokens=1000,
            system=(
                "You map research topics to arXiv category codes. Return 1-4 codes from the official "
                "arXiv taxonomy (for example cond-mat.str-el, cond-mat.mtrl-sci, quant-ph, "
                "physics.optics, cs.CL) where new papers on the topic are most often posted."
            ),
            messages=[
                {
                    "role": "user",
                    "content": json.dumps(
                        {k: topic.get(k) for k in ("name", "description", "keywords")},
                        ensure_ascii=False,
                    ),
                }
            ],
            output_config={
                "effort": "low",
                "format": {
                    "type": "json_schema",
                    "schema": {
                        "type": "object",
                        "properties": {
                            "categories": {"type": "array", "items": {"type": "string"}}
                        },
                        "required": ["categories"],
                        "additionalProperties": False,
                    },
                },
            },
        )
        data = json.loads(next(b.text for b in resp.content if b.type == "text"))
        cats = [
            c.strip()
            for c in data.get("categories", [])
            if isinstance(c, str) and CATEGORY_RE.match(c.strip())
        ]
        if cats:
            return cats[:4]
    except Exception as e:  # fall back to the defaults rather than failing the update
        print(f"Could not choose categories automatically: {e}", file=sys.stderr)
    return default_categories(cfg)


def _find_topic(topics: list[dict], name) -> dict:
    for t in topics:
        if topic_key(t["name"]) == topic_key(name or ""):
            return t
    raise TopicError(
        f'There is no topic named "{name}". Check the name on the homepage Topics tab.'
    )


def apply_request(body: str, cfg: dict) -> tuple[list[dict], str]:
    req = extract_request(body)
    action = str(req.get("action")).strip()
    current = load_topics(cfg) if TOPICS_PATH.exists() else []
    notes_en: list[str] = []

    if action == "replace":
        if "base" in req:
            import hashlib

            base = hashlib.sha256(
                json.dumps(current, sort_keys=True).encode()
            ).hexdigest()
            if req["base"] != base:
                raise TopicError(
                    "Settings changed. Reload the dashboard before editing again."
                )
        topics = validate_topics(req.get("topics"))
    elif action == "change_keyword":
        topic = _find_topic(current, req.get("topic"))
        k = req.get("keyword")
        if not isinstance(k, str) or k not in topic["settings"]:
            raise TopicError("Unknown keyword.")
        change = req.get("change")
        if change == "Remove":
            topic["keywords"].remove(k)
            current = [t for t in current if t["keywords"]]
        elif change in ("Pause", "Resume"):
            topic["settings"][k]["paused"] = change == "Pause"
        elif change == "Set target":
            topic["settings"][k]["count"] = req.get("count")
        else:
            raise TopicError("Unknown keyword change.")
        topics = validate_topics(current)
    elif action == "add_keywords":
        if "REPLACE ME" in req.get("keywords", []):
            raise TopicError("Replace the placeholder with your keyword.")
        topics = current
        topic = _find_topic(topics, req.get("topic"))
        new = _clean_terms(
            _as_list(req.get("keywords"), "keywords", topic["name"]),
            "keywords",
            topic["name"],
            MAX_KEYWORDS,
            MAX_KEYWORD,
        )
        have = {k.casefold() for k in topic["keywords"]}
        added = [k for k in new if k.casefold() not in have]
        if not added:
            notes_en.append(
                f'{topic["name"]} already has {", ".join(new) or "these keywords"}.'
            )
        topic["keywords"] += added
        topics = validate_topics(topics)
    elif action == "add_topic":
        topics = current + [validate_topic(req.get("topic"))]
        topics = validate_topics(topics)
    else:
        raise TopicError(
            f'Unknown action "{action}". Use replace, add_keywords or add_topic.'
        )

    for t in topics:
        if not t["categories"]:
            t["categories"] = suggest_categories(t, cfg)
            notes_en.append(
                f'Claude chose categories for {t["name"]}: {", ".join(t["categories"])}.'
            )

    lines = ["**Topics updated.** They take effect from the next digest.", ""]
    for en in notes_en:
        lines += [en, ""]
    for t in topics:
        lines.append(
            f'- **{t["name"]}**: {", ".join(t["keywords"])} ({", ".join(t["categories"])})'
        )
    return topics, "\n".join(lines) + "\n"


# ─────────────────────────────────────────────
# Homepage
# ─────────────────────────────────────────────
def homepage_settings(cfg: dict) -> dict | None:
    """Where the homepage is published. Defaults to <owner>/<owner>.github.io under /papers/."""
    hp = cfg.get("homepage") or {}
    if hp.get("enabled") is False:
        return None
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER", "")
    repo = str(
        hp.get("repo") or (f"{owner}/{owner}.github.io" if owner else "")
    ).strip()
    if "/" not in repo:
        return None
    path = str(hp.get("path", "papers")).strip().strip("/")
    url = str(hp.get("url") or "").strip()
    if not url:
        o, name = repo.split("/", 1)
        if name.lower() == f"{o.lower()}.github.io":
            base = f"https://{name.lower()}"
        else:
            base = f"https://{o.lower()}.github.io/{name}"
        url = f"{base}/{path}" if path else base
    o, name = repo.split("/", 1)
    home = (
        f"https://{name.lower()}/"
        if name.lower() == f"{o.lower()}.github.io"
        else f"https://{o.lower()}.github.io/{name}/"
    )
    return {
        "repo": repo,
        "branch": str(hp.get("branch") or ""),
        "path": path,
        "url": url.rstrip("/") + "/",
        "home": str(hp.get("home_url") or home),
        "title": str(hp.get("title") or "Daily papers"),
        # Jekyll homepages also get the picks as site data (used by the About and arXiv picks pages)
        "data_file": str(hp.get("data_file", "_data/daily_papers.json") or ""),
        "keep_days": int(hp.get("keep_days", 120)),
    }


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


def jekyll_days(keep_days: int) -> list[dict]:
    """The digest archive in the format the Jekyll homepage reads from _data/daily_papers.json."""
    days = []
    for path in sorted((SITE_DATA_DIR / "digests").glob("*.json"), reverse=True)[
        :keep_days
    ]:
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        papers = [
            {
                "id": p["id"],
                "title": p["title"],
                "authors": p["authors"],
                "categories": p["categories"],
                "url": p["url"],
                "pdf": p["pdf"],
                "score": p["score"],
                "topic": t["name"],
                "summary": p.get("summary_en", ""),
                "summary_ko": p.get("summary_ko", ""),
            }
            for t in d.get("topics", [])
            for p in t.get("papers", [])
        ]
        if papers:
            days.append(
                {
                    "date": d["date"],
                    "scanned": d.get("n_scanned", 0),
                    "categories": [
                        t["name"] for t in d.get("topics", []) if t.get("papers")
                    ],
                    "papers": papers,
                }
            )
    return days


def build_site(out: Path, root: Path | None, cfg: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SITE_DIR / "index.html", out / "index.html")
    data_out = out / "data"
    if SITE_DATA_DIR.exists():
        shutil.copytree(
            SITE_DATA_DIR,
            data_out,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("private-links"),
        )
    from views import build_html

    for path in (data_out / "digests").glob("????-??-??.json"):
        day = json.loads(path.read_text())
        _write_json(
            path.with_suffix(".view.json"),
            {"html": build_html(day, None, None, web=True)},
        )
    if not (data_out / "index.json").exists():
        _write_json(data_out / "index.json", {"dates": []})

    settings = homepage_settings(cfg) or {
        "title": "Daily papers",
        "url": "",
        "home": "",
        "data_file": "",
        "keep_days": 120,
    }
    import hashlib

    current = load_topics(cfg)
    _write_json(
        data_out / "topics.json",
        {
            "topics": current,
            "base": hashlib.sha256(
                json.dumps(current, sort_keys=True).encode()
            ).hexdigest(),
        },
    )
    _write_json(
        data_out / "site.json",
        {
            "title": settings["title"],
            "url": settings["url"],
            "home": settings["home"],
            "repo": os.environ.get(
                "GITHUB_REPOSITORY", ""
            ),  # where topic edits are sent as issues
        },
    )

    # A Jekyll homepage (it has _config.yml at its root) shows the picks on its own pages too
    if root is not None and settings["data_file"] and (root / "_config.yml").exists():
        _write_json(root / settings["data_file"], jekyll_days(settings["keep_days"]))
        print(f"Wrote {settings['data_file']} for the Jekyll site")
    elif root is not None and settings["data_file"]:
        print(
            "No _config.yml at the homepage root, so the Jekyll data file was not written. "
            "If your Jekyll files are inside a subfolder, move them to the repository root."
        )


# ─────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────
def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_apply = sub.add_parser(
        "apply", help="apply a topic change request from the ISSUE_BODY env var"
    )
    p_apply.add_argument(
        "--result",
        default="topics_result.md",
        help="file to write the reply comment to",
    )
    sub.add_parser("homepage", help="print homepage settings for $GITHUB_OUTPUT")
    p_site = sub.add_parser("build-site", help="assemble the homepage files")
    p_site.add_argument("out")
    p_site.add_argument("--root", help="root of the homepage repository")
    args = parser.parse_args()
    cfg = load_config()

    if args.cmd == "apply":
        result = Path(args.result)
        try:
            topics, message = apply_request(os.environ.get("ISSUE_BODY", ""), cfg)
        except TopicError as e:
            result.write_text(
                f"**Could not update topics.** {e}\n\n" "", encoding="utf-8"
            )
            print(e, file=sys.stderr)
            return 1
        save_topics(topics)
        result.write_text(message, encoding="utf-8")
        print(message)
        return 0

    if args.cmd == "homepage":
        s = homepage_settings(cfg)
        if s is None:
            print("enabled=false")
        else:
            print("enabled=true")
            for k in ("repo", "branch", "path", "url"):
                print(f"{k}={s[k]}")
        return 0

    if args.cmd == "build-site":
        build_site(Path(args.out), Path(args.root) if args.root else None, cfg)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
