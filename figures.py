"""Extract arXiv figure previews, with a caption-based PDF fallback."""

from pathlib import Path
from urllib.parse import urljoin, urlsplit
from io import BytesIO
import re, time, logging
import requests
from bs4 import BeautifulSoup
import pymupdf as fitz
from PIL import Image, ImageDraw, ImageFont
from views import rank

ROOT = Path(__file__).resolve().parent
MEDIA = ROOT / "site/data/media"
last = 0


def get(url):
    global last
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "arxiv.org":
        raise ValueError("Unexpected source")
    time.sleep(max(0, 3.1 - (time.monotonic() - last)))
    last = time.monotonic()
    with requests.get(
        url,
        timeout=14,
        stream=True,
        allow_redirects=False,
        headers={"User-Agent": "personal-paper-digest/3"},
    ) as r:
        if r.status_code != 200:
            raise ValueError(r.status_code)
        data = bytearray()
        for block in r.iter_content(65536):
            data.extend(block)
            if len(data) > 32_000_000:
                raise ValueError("File too large")
        return bytes(data)


def from_pdf(data):
    with fitz.open(stream=data, filetype="pdf") as doc:
        for page in doc.pages(stop=min(9, len(doc))):
            blocks = page.get_text("blocks")
            for x, y, r, b, txt, *_ in blocks:
                if not re.match(
                    r"^(?:Fig(?:ure)?\.?\s*\d+)\s*[.:|–-]", txt.strip(), re.I
                ):
                    continue
                w = page.rect.width
                left, right = (
                    (0, w)
                    if r - x > w * 0.53
                    else ((0, w / 2) if x < w * 0.45 else (w / 2, w))
                )
                top = max(
                    [12]
                    + [
                        q[3]
                        for q in blocks
                        if q[3] < y
                        and q[0] < right - 10
                        and q[2] > left + 10
                        and len(q[4].split()) >= 15
                        and q[6] == 0
                    ]
                )
                clip = fitz.Rect(left + 4, top + 2, right - 4, y - 1)
                if clip.height < 75 or clip.width > 1000 or clip.height > 1200:
                    continue
                if not any(
                    clip.intersects(fitz.Rect(item["bbox"]))
                    for item in page.get_image_info()
                ) and not any(clip.intersects(d["rect"]) for d in page.get_drawings()):
                    continue
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=clip, alpha=False)
                yield Image.frombytes(
                    "RGB", (pix.width, pix.height), pix.samples
                ), " ".join(txt.split())[:200], page.number + 1


def extract(p, count):
    url = "https://arxiv.org/html/" + p["id"]
    try:
        soup = BeautifulSoup(get(url), "html.parser")
        found = []
        for fig in soup.select("figure"):
            cap = fig.find("figcaption")
            imgs = fig.select("img[src]")
            if cap and len(imgs) == 1:
                txt = cap.get_text(" ", strip=True)
                if re.match(r"Fig(?:ure)?\.?\s*\d", txt, re.I):
                    weight = len(
                        set(re.findall(r"\w{5,}", txt.lower()))
                        & set(re.findall(r"\w{5,}", p["title"].lower()))
                    )
                    found.append((weight, txt, urljoin(url, imgs[0]["src"])))
        results = []
        for _, txt, src in sorted(found, key=lambda x: -x[0])[:count]:
            img = Image.open(BytesIO(get(src)))
            if img.width >= 220 and img.height >= 90:
                img.load()
                results.append((img, txt[:200], 0))
        if results:
            return results
    except Exception as e:
        logging.info("HTML unavailable for %s: %s", p["id"], e)
    import itertools

    return list(
        itertools.islice(from_pdf(get("https://arxiv.org/pdf/" + p["id"])), count)
    )


def plot(p, path):
    img = Image.new("RGB", (620, 366), "white")
    d = ImageDraw.Draw(img)

    def label(x, y, t):
        d.text((x, y), t, fill="#50627c", font=ImageFont.load_default(size=21))

    label(12, 4, "Potential impact")
    for i in range(0, 101, 25):
        x, y = 62 + 5 * i, 294 - 2.45 * i
        d.line((x, 49, x, 294), fill="#dce4f0", width=2)
        d.line((62, y, 562, y), fill="#dce4f0", width=2)
        label(x - 9, 299, str(i))
        label(10, y - 9, str(i))
    label(259, 337, "Novelty")
    for x, y in p["peers"]:
        d.circle((62 + x * 5, 294 - y * 2.45), 7, fill="#9bb3d4")
    d.circle(
        (62 + p["novelty"] * 5, 294 - p["impact"] * 2.45),
        13,
        fill="#e45629",
        outline="white",
        width=3,
    )
    img.save(path)


def enrich(d, dry, cfg):
    folder = ROOT / "preview-media" if dry else MEDIA
    folder.mkdir(exist_ok=True, parents=True)
    count = max(1, min(2, int(cfg.get("figures_per_paper", 1))))
    start = time.monotonic()
    for p in rank(d):
        name = re.sub(r"[^a-zA-Z0-9.-]", "_", p["id"])
        p["plot"] = name + "-map.png"
        plot(p, folder / p["plot"])
        p["figures"] = []
        try:
            if time.monotonic() - start > cfg.get("figure_budget_seconds", 480):
                continue
            for i, (im, cap, page) in enumerate(extract(p, count)):
                im.thumbnail((1200, 1250))
                bg = Image.new("RGB", im.size, "white")
                rgba = im.convert("RGBA")
                bg.paste(rgba, mask=rgba.getchannel("A"))
                file = f"{name}-{i}.jpg"
                bg.save(folder / file, quality=85, optimize=True)
                p["figures"].append(dict(file=file, caption=cap, page=page))
        except Exception as e:
            logging.warning("Figure unavailable for %s: %s", name, e)


def attach_images(msg, html):
    for file in set(re.findall(r"cid:([\w.-]+)@digest", html)):
        msg.get_payload()[-1].add_related(
            (MEDIA / file).read_bytes(),
            maintype="image",
            subtype="png" if file.endswith(".png") else "jpeg",
            cid=f"<{file}@digest>",
            disposition="inline",
        )
