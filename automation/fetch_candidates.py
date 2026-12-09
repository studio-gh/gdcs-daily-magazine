#!/usr/bin/env python3
"""Collect and normalize fresh RSS/Atom candidates without external packages."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

if __package__:
    from .creative_ai import creative_ai_candidate, creative_ai_event_key
else:
    from creative_ai import creative_ai_candidate, creative_ai_event_key

CREATIVE_AI_LOOKBACK_HOURS = 24 * 7

USER_AGENT = "CreativeIntelligenceMagazine/1.0 (+https://github.com/studio-gh/gdcs-daily-magazine)"


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def text_of(node: ET.Element, names: set[str]) -> str:
    for child in node.iter():
        if local_name(child.tag) in names and child.text:
            return " ".join(child.text.split())
    return ""


def link_of(node: ET.Element) -> str:
    for child in node.iter():
        if local_name(child.tag) != "link":
            continue
        href = child.attrib.get("href", "").strip()
        rel = child.attrib.get("rel", "alternate")
        if href and rel in {"alternate", ""}:
            return href
        if child.text and child.text.strip().startswith("http"):
            return child.text.strip()
    return text_of(node, {"guid", "id"})


def strip_markup(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(value.split())[:1000]


def image_of(node: ET.Element, raw_description: str) -> str:
    """Return the best feed-provided image without fetching the article page."""
    for child in node.iter():
        name = local_name(child.tag)
        if name not in {"thumbnail", "content", "enclosure"}:
            continue
        candidate = (child.attrib.get("url") or child.attrib.get("href") or "").strip()
        media_type = child.attrib.get("type", "").lower()
        medium = child.attrib.get("medium", "").lower()
        if candidate.startswith("//"):
            candidate = "https:" + candidate
        if candidate.startswith(("http://", "https://")) and (
            name == "thumbnail" or medium == "image" or media_type.startswith("image/")
        ):
            return candidate
    match = re.search(r"<img[^>]+src=[\"']([^\"']+)[\"']", html.unescape(raw_description or ""), re.I)
    if match:
        candidate = match.group(1)
        if candidate.startswith("//"):
            candidate = "https:" + candidate
        if candidate.startswith(("http://", "https://")):
            return candidate
    return ""


def image_from_html(payload: str) -> str:
    """Extract the strongest social-preview image from an article document."""
    for tag in re.findall(r"<meta\b[^>]*>", payload or "", re.I):
        attributes = {
            key.lower(): html.unescape(value.strip())
            for key, _, value in re.findall(r"""([:\w-]+)\s*=\s*(["'])(.*?)\2""", tag, re.I | re.S)
        }
        marker = (attributes.get("property") or attributes.get("name") or "").lower()
        if marker in {"og:image", "og:image:url", "twitter:image", "twitter:image:src"}:
            candidate = attributes.get("content", "")
            if candidate.startswith("//"):
                candidate = "https:" + candidate
            if candidate.startswith(("http://", "https://")):
                return candidate
    return ""


def article_image(url: str) -> str:
    """Fetch only enough article HTML to recover its declared preview artwork."""
    try:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml",
            },
        )
        with urllib.request.urlopen(request, timeout=8) as response:
            payload = response.read(900_000)
            charset = response.headers.get_content_charset() or "utf-8"
        return urllib.parse.urljoin(url, image_from_html(payload.decode(charset, errors="replace")))
    except Exception:
        return ""


def parse_date(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        pass
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def canonical_url(value: str) -> str:
    try:
        parsed = urllib.parse.urlsplit(value)
        query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        query = [(k, v) for k, v in query if not k.lower().startswith("utm_") and k.lower() not in {"ref", "source"}]
        return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc.lower(), parsed.path.rstrip("/"), urllib.parse.urlencode(query), ""))
    except ValueError:
        return value


def normalized_title(value: str) -> str:
    value = re.sub(r"\s+[|–—-]\s+[^|–—-]{2,40}$", "", value)
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def fetch_source(source: dict, cutoff: datetime, creative_ai_cutoff: datetime | None = None) -> list[dict]:
    request = urllib.request.Request(source["url"], headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"})
    with urllib.request.urlopen(request, timeout=25) as response:
        payload = response.read(4_000_000)
    root = ET.fromstring(payload)
    nodes = [node for node in root.iter() if local_name(node.tag) in {"item", "entry"}]
    results = []
    for node in nodes:
        title = strip_markup(text_of(node, {"title"}))
        url = canonical_url(link_of(node))
        if not title or not url.startswith(("http://", "https://")):
            continue
        published_raw = text_of(node, {"pubdate", "published", "date"}) or text_of(node, {"updated"})
        published = parse_date(published_raw)
        if published and published.astimezone(timezone.utc) < (creative_ai_cutoff or cutoff):
            continue
        raw_description = text_of(node, {"description", "summary", "content", "encoded"})
        description = strip_markup(raw_description)
        item_source = strip_markup(text_of(node, {"source"})) or source["name"]
        if urllib.parse.urlsplit(item_source).scheme or re.search(r"\.(?:avif|gif|jpe?g|png|webp)(?:\?|$)", item_source, re.I):
            item_source = source["name"]
        norm = normalized_title(title)
        fingerprint = hashlib.sha1(f"{norm}|{url}".encode()).hexdigest()[:16]
        row = {
            "title": title,
            "url": url,
            "publication": item_source,
            "feed": source["name"],
            "category": source["category"],
            "source_tier": source["tier"],
            "published": published.astimezone(timezone.utc).isoformat() if published else "",
            "summary": description,
            "image": image_of(node, raw_description),
            "candidate_fingerprint": fingerprint,
            "primary_source": bool(source.get("primary_source")),
        }
        current = not published or published.astimezone(timezone.utc) >= cutoff
        has_ai_signal = creative_ai_candidate(row)
        # Dedicated first-party sources supplement the AI desk, not the broad
        # magazine pool. Older articles are admitted only to that desk.
        if not has_ai_signal and (not current or source.get("creative_ai_only")):
            continue
        if has_ai_signal and not published and source.get("creative_ai_only"):
            continue
        results.append(row)
    return results


def bounded_candidates(candidates: list[dict], limit: int) -> list[dict]:
    """Reserve up to one fifth of the pool for relevant, dated creative-AI coverage."""
    if limit < 1:
        return []
    ranked = sorted(candidates, key=lambda row: (row["source_tier"], row["published"]), reverse=True)
    ai_ranked = sorted(
        (row for row in ranked if row.get("published") and creative_ai_candidate(row)),
        key=lambda row: (bool(row.get("primary_source")), row["source_tier"], row["published"]),
        reverse=True,
    )
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    seen_ai_events: set[str] = set()
    chosen: list[dict] = []

    def add(row: dict) -> None:
        url = row["url"]
        norm = normalized_title(row["title"])
        event_key = creative_ai_event_key(row)
        if url in seen_urls or norm in seen_titles or (event_key and event_key in seen_ai_events):
            return
        seen_urls.add(url)
        seen_titles.add(norm)
        if event_key:
            seen_ai_events.add(event_key)
        chosen.append(row)

    reserve = min(12, max(1, limit // 5))
    for row in ai_ranked:
        if len(chosen) >= reserve:
            break
        add(row)
    for row in ranked:
        if len(chosen) >= limit:
            break
        add(row)
    return chosen


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", default="automation/sources.json")
    parser.add_argument("--output", default=".cache/candidates.json")
    parser.add_argument("--hours", type=int, default=60)
    parser.add_argument("--max-candidates", type=int, default=60)
    args = parser.parse_args()

    sources = json.loads(Path(args.sources).read_text())
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=args.hours)
    creative_ai_cutoff = now - timedelta(hours=max(args.hours, CREATIVE_AI_LOOKBACK_HOURS))
    candidates: list[dict] = []
    failures: list[dict] = []

    def collect(source: dict) -> tuple[list[dict], dict | None]:
        try:
            return fetch_source(source, cutoff, creative_ai_cutoff), None
        except Exception as exc:  # A broken feed should not stop publication.
            return [], {"source": source["name"], "error": str(exc)[:180]}

    with ThreadPoolExecutor(max_workers=8) as pool:
        for rows, failure in pool.map(collect, sources):
            candidates.extend(rows)
            if failure:
                failures.append(failure)
    unique = bounded_candidates(candidates, args.max_candidates)

    missing_images = [item for item in unique if not item.get("image")]
    if missing_images:
        with ThreadPoolExecutor(max_workers=8) as pool:
            recovered = pool.map(article_image, (item["url"] for item in missing_images))
            for item, recovered_image in zip(missing_images, recovered):
                if recovered_image:
                    item["image"] = recovered_image

    output = {"generated_at": datetime.now(timezone.utc).isoformat(), "candidate_count": len(unique), "failures": failures, "candidates": unique}
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    print(f"Collected {len(unique)} unique candidates from {len(sources) - len(failures)}/{len(sources)} sources")
    if failures:
        print("Feed failures: " + ", ".join(row["source"] for row in failures), file=sys.stderr)
    return 0 if unique else 2


if __name__ == "__main__":
    raise SystemExit(main())
