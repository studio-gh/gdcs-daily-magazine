#!/usr/bin/env python3
"""Validate AI output and produce a deterministic issue if AI is unavailable."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

if __package__:
    from .creative_ai import creative_ai_candidate, creative_ai_event_key
else:
    from creative_ai import creative_ai_candidate, creative_ai_event_key

AI_BEAT = "AI + Creativity"
AI_SECTION = "ai_creativity"
SECTION_LIMITS = {AI_SECTION: 5, "top_stories": 16, "campaigns": 7, "inspiration": 7}
CAMPAIGN_TERMS = {"campaign", "brand", "rebrand", "identity", "packaging", "ooh", "advertising"}
INSPIRATION_TERMS = {"typography", "illustration", "editorial", "studio", "exhibition", "photography", "motion", "culture"}
TOOL_TERMS = {"figma", "adobe", "canva", "framer", "webflow", "runway", "midjourney", "openai", "powerpoint", "slides"}
MOTION_TERMS = {"motion", "animation", "film", "video", "vfx", "3d", "cinematic", "title sequence"}
SOCIAL_TERMS = {"social", "tiktok", "instagram", "reels", "creator", "content", "community", "influencer"}
GRAPHIC_TERMS = {"graphic", "typography", "typeface", "identity", "branding", "editorial", "poster", "packaging", "illustration"}
CREATIVE_WORK_TERMS = GRAPHIC_TERMS | MOTION_TERMS | SOCIAL_TERMS | TOOL_TERMS | {
    "art direction", "campaign", "creative", "design system", "designer", "image", "layout", "logo", "photography", "presentation", "rebrand", "website"
}
DESIGN_NATIVE_FEEDS = {"Creative Boom", "It's Nice That", "Design Week", "PRINT Magazine", "BP&O", "Motionographer"}


def beat_from(item: dict) -> str:
    if creative_ai_candidate(item):
        return AI_BEAT
    text = f"{item.get('title', '')} {item.get('summary', '')} {item.get('category', '')}".lower()
    category = item.get("category", "")
    if category == "motion-video" or any(term in text for term in MOTION_TERMS):
        return "Motion + video"
    if category in {"social-creative", "campaigns"} or any(term in text for term in SOCIAL_TERMS):
        return "Social + campaigns"
    if category in {"graphic-design", "branding", "design-culture"} or any(term in text for term in GRAPHIC_TERMS):
        return "Graphic design"
    return "Tools + workflow"


def extract_json(raw: str) -> dict | None:
    if not raw.strip():
        return None
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.I | re.S)
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(raw[start : end + 1])
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        return None


def company_from(item: dict) -> str:
    host = urlsplit(item["url"]).netloc.removeprefix("www.")
    title = item["title"]
    for term in sorted(TOOL_TERMS, key=len, reverse=True):
        if term in title.lower():
            return term.title()
    return item.get("publication") or host


def fallback_story(item: dict, date: str, flag: str) -> dict:
    summary = item.get("summary") or f"{item['title']} is a fresh signal from {item.get('publication', 'the source')}."
    summary = " ".join(summary.split())[:420]
    company = company_from(item)
    slug = re.sub(r"[^a-z0-9]+", "-", f"{company}-{item['title'][:70]}".lower()).strip("-")
    return {
        "title": item["title"],
        "source_title": item["title"],
        "url": item["url"],
        "source": item.get("publication") or item.get("feed") or "Source",
        "published": item.get("published", ""),
        "company": company,
        "summary": summary,
        "why": "The signal is specific enough to test, reference or discuss in a creative-team context.",
        "practical": "Open the source, identify the concrete visual or workflow move, and decide whether it belongs in a live brief.",
        "fingerprint": f"{slug[:110]}-{date}",
        "flag": flag,
        "image": item.get("image", ""),
        "beat": beat_from(item),
    }


def candidate_score(item: dict) -> float:
    text = f"{item['title']} {item.get('summary', '')} {item.get('category', '')}".lower()
    score = float(item.get("source_tier", 1)) * 3
    score += sum(1.3 for term in TOOL_TERMS | CAMPAIGN_TERMS | INSPIRATION_TERMS if term in text)
    if item.get("summary"):
        score += 1
    if item.get("published"):
        score += 1
    return score


def magazine_worthy(item: dict) -> bool:
    text = f"{item.get('title', '')} {item.get('summary', '')}".lower()
    feed = item.get("feed") or item.get("publication") or ""
    category = item.get("category", "")
    if feed in DESIGN_NATIVE_FEEDS:
        return True
    if category in {"graphic-design", "branding", "motion-video", "campaigns", "social-creative", "presentations"}:
        return any(term in text for term in CREATIVE_WORK_TERMS)
    if category in {"creative-tools", "creative-ai", "creative-technology"}:
        return any(term in text for term in CREATIVE_WORK_TERMS - {"content", "community"})
    return False


def creative_ai_takeaway(item: dict) -> tuple[str, str]:
    headline = item.get("title", "").lower()
    if "claude design" in headline and ("moved" in headline or "standalone" in headline):
        return ("The separate design workspace is closing; projects and feedback do not move together.",
                "Check whether a project owner needs to move or export it and preserve important discussion separately.")
    if "figma" in headline and "agent" in headline and "video" in headline:
        return ("A motion reference can now be supplied to the agent without converting it to stills.",
                "Test with a short, cleared MP4 and compare its proposed timing or composition against the brief.")
    if "figma" in headline and "chatgpt" in headline:
        return ("The handoff is an editable canvas rather than a screenshot or flattened export.",
                "In an approved scratch file, compare one layout change made in ChatGPT with the same change made directly in Figma.")
    if "nano banana" in headline:
        return ("Image edits are useful only if enough of the original stays consistent across variations.",
                "Make one change to a fictional mockup, then compare typography, proportions and untouched details side by side.")
    if "muse" in headline:
        return ("A regional rollout changes who can try the workflow, not which connected features their account has.",
                "Check local connector availability with a fictional design brief before relying on it for production.")
    return ("Judge this change against a specific creative task, not the launch demo.",
            "Try one non-sensitive brief and check what stays editable and what still needs manual cleanup.")


def ai_candidate_date(item: dict, date: str) -> bool:
    try:
        age = (datetime.fromisoformat(date).date() - datetime.fromisoformat(item.get("published", "")).date()).days
        return 0 <= age <= 7
    except (TypeError, ValueError):
        return False


def ai_event_key(item: dict) -> str:
    return creative_ai_event_key(item) or item["url"]


def ai_fallback(item: dict, date: str) -> dict:
    story = fallback_story(item, date, "Creative AI update")
    story["ai_event"] = ai_event_key(item)
    story["why"], story["practical"] = creative_ai_takeaway(item)
    return story


def ranked_ai(candidates: list[dict], date: str) -> list[dict]:
    return sorted((item for item in candidates if creative_ai_candidate(item) and ai_candidate_date(item, date)),
                  key=lambda row: (row.get("published", "")[:10], bool(row.get("primary_source")), candidate_score(row)), reverse=True)


def deterministic_issue(candidates: list[dict], date: str, friday: bool) -> dict:
    ranked = sorted(candidates, key=candidate_score, reverse=True)
    used: set[str] = set()
    ai, events = [], set()
    for item in ranked_ai(candidates, date):
        event = ai_event_key(item)
        if event in events:
            continue
        events.add(event)
        used.add(item["url"])
        ai.append(ai_fallback(item, date))
        if len(ai) >= SECTION_LIMITS[AI_SECTION]:
            break

    def take(predicate, count: int, flag: str) -> list[dict]:
        result = []
        for item in ranked:
            if item["url"] in used or creative_ai_candidate(item) or not magazine_worthy(item) or not predicate(item):
                continue
            used.add(item["url"])
            result.append(fallback_story(item, date, flag))
            if len(result) == count:
                break
        return result

    groups = [
        take(lambda row: beat_from(row) == "Graphic design", 5, "Feature candidate"),
        take(lambda row: beat_from(row) == "Motion + video", 3, "Feature candidate"),
        take(lambda row: beat_from(row) == "Social + campaigns", 3, "Client reference"),
        take(lambda row: beat_from(row) == "Tools + workflow", 3, "Tool test"),
    ]
    top = [group[index] for index in range(max(map(len, groups), default=0)) for group in groups if index < len(group)]
    if len(top) < 14:
        top += take(lambda row: magazine_worthy(row), 14 - len(top), "Design-ops lesson")
    campaigns = take(lambda row: row.get("category") in {"campaigns", "social-creative"} or any(term in row["title"].lower() for term in CAMPAIGN_TERMS | SOCIAL_TERMS), 6, "Client reference")
    inspiration = take(lambda row: row.get("category") in {"design-culture", "graphic-design", "branding", "motion-video"} or any(term in row["title"].lower() for term in INSPIRATION_TERMS | GRAPHIC_TERMS | MOTION_TERMS), 6, "Moodboard fuel")
    weekly = None
    if friday:
        lead = (top + campaigns + inspiration)[:1]
        weekly = {
            "title": "The Week Stayed Open",
            "theme": "The strongest creative signals favored usable systems and specific visual decisions over novelty alone.",
            "editors_letter": "This automated holding edition preserves the week’s strongest verified signals. Its selections passed source, freshness and duplicate checks even though the AI editorial pass was unavailable.",
            "cover_story": {"headline": lead[0]["title"] if lead else "A quieter week", "dek": lead[0]["why"] if lead else "Only verified signals made the issue.", "body": lead[0]["summary"] if lead else "The candidate pool did not support a larger lead.", "takeaway": lead[0]["practical"] if lead else "Keep watching."},
            "tool_radar": [{"title": row["title"], "recommendation": "Watch", "note": row["practical"], "url": row["url"]} for row in top[:5]],
            "studio_signals": [{"title": row["title"], "move": row["summary"], "lesson": row["practical"], "url": row["url"]} for row in campaigns[:5]],
            "steal_this_move": {"title": "Preserve editability", "origin": "This week’s tool signals", "method": "Test what remains changeable after generation.", "exercise": "Hand one generated asset to a teammate and measure the revision cost."},
            "debate": {"question": "Is finished-looking output hiding production debt?", "side_a": "Speed expands exploration.", "side_b": "Flattened output moves cost downstream.", "position": "Judge the working file, not only the preview."},
            "moodboard": [{"title": row["title"], "look_at": row["practical"], "url": row["url"]} for row in inspiration[:8]],
            "watchlist": [row["title"] for row in top[5:10]],
            "team_actions": ["Test one tool on a live brief.", "Save one visual reference with a written reason.", "Discuss the debate question in critique."],
        }
    return {
        "date": date,
        "issue_title": "The Daily Edit",
        "editor_note": "Today’s issue favors concrete workflow changes, visual systems and studio references over generic technology news. Automated fallback selection was used, so the source desk remains the final authority.",
        AI_SECTION: ai,
        "top_stories": top,
        "campaigns": campaigns,
        "inspiration": inspiration,
        "watchlist": [row["title"] for row in ranked if row["url"] not in used and not creative_ai_candidate(row)][:7],
        "weekly_issue": weekly,
    }


def validate_ai(issue: dict, candidates: list[dict], date: str) -> dict | None:
    allowed = {row["url"]: row for row in candidates}
    issue["date"] = date
    seen: set[str] = set()
    total = 0
    ai_events: set[str] = set()
    for section, limit in SECTION_LIMITS.items():
        clean = []
        for story in (issue.get(section) or []):
            if not isinstance(story, dict) or story.get("url") not in allowed or story["url"] in seen:
                continue
            candidate = allowed[story["url"]]
            is_creative_ai = creative_ai_candidate(candidate)
            if is_creative_ai != (section == AI_SECTION):
                continue
            if is_creative_ai and (not ai_candidate_date(candidate, date) or ai_event_key(candidate) in ai_events):
                continue
            story["source_title"] = candidate["title"]
            story["url"] = candidate["url"]
            story["source"] = story.get("source") or candidate.get("publication") or candidate.get("feed")
            story["published"] = candidate.get("published", "")
            story["image"] = candidate.get("image", "")
            story["beat"] = beat_from(candidate)
            for field in ("title", "company", "summary", "why", "practical", "fingerprint", "flag"):
                story[field] = str(story.get(field, "")).strip()
            if not all(story[field] for field in ("title", "summary", "why", "practical", "fingerprint")):
                continue
            seen.add(story["url"])
            if is_creative_ai:
                story["ai_event"] = ai_event_key(candidate)
                ai_events.add(story["ai_event"])
            clean.append(story)
            total += 1
            if len(clean) >= limit:
                break
        if section == AI_SECTION:
            for candidate in ranked_ai(candidates, date):
                if len(clean) >= limit:
                    break
                event = ai_event_key(candidate)
                if event in ai_events or candidate["url"] in seen:
                    continue
                seen.add(candidate["url"])
                ai_events.add(event)
                clean.append(ai_fallback(candidate, date))
                total += 1
        issue[section] = clean
    if total < 5:
        return None
    issue["issue_title"] = str(issue.get("issue_title") or "The Daily Edit")[:100]
    issue["editor_note"] = str(issue.get("editor_note") or "A selective daily brief for creative teams.")[:900]
    issue["watchlist"] = [str(value)[:260] for value in issue.get("watchlist", []) if str(value).strip()][:8]
    return issue


def exclude_recent_ai(candidates: list[dict], history: dict, date: str) -> list[dict]:
    recent_keys, recent_urls = set(), set()
    for previous in history.get("issues", []):
        if previous.get("date") == date or not ai_candidate_date({"published": previous.get("date")}, date):
            continue
        for story in previous.get("stories", []):
            if story.get("url") and (story.get("ai_event") or story.get("flag") == "Creative AI update"):
                recent_urls.add(story["url"])
                recent_keys.add(story.get("ai_event") or ai_event_key(story))
    return [item for item in candidates if not creative_ai_candidate(item)
            or (item["url"] not in recent_urls and ai_event_key(item) not in recent_keys)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", default=".cache/copilot-output.txt")
    parser.add_argument("--candidates", default=".cache/candidates.json")
    parser.add_argument("--output", default="data/latest.json")
    parser.add_argument("--history", default="data/history.json")
    args = parser.parse_args()

    candidate_data = json.loads(Path(args.candidates).read_text())
    candidates = candidate_data.get("candidates", [])
    candidate_count = len(candidates)
    now = datetime.now(ZoneInfo("America/Sao_Paulo"))
    date = now.date().isoformat()
    history_path = Path(args.history)
    history = json.loads(history_path.read_text()) if history_path.is_file() else {"issues": []}
    # Honor an addendum on the prior homepage even when its original archive
    # index/history was deliberately not republished.
    previous_path = history_path.with_name("latest.json")
    if previous_path.is_file():
        previous = json.loads(previous_path.read_text())
        history.setdefault("issues", []).append({"date": previous.get("date"), "stories": previous.get(AI_SECTION, [])})
    candidates = exclude_recent_ai(candidates, history, date)
    raw_path = Path(args.raw)
    parsed = extract_json(raw_path.read_text(errors="replace") if raw_path.exists() else "")
    issue = validate_ai(parsed, candidates, date) if parsed else None
    method = "copilot"
    if issue is None:
        issue = deterministic_issue(candidates, date, now.weekday() == 4)
        method = "deterministic-fallback"
    issue["generation_method"] = method
    issue["candidate_count"] = candidate_count
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(issue, indent=2, ensure_ascii=False) + "\n")
    print(f"Normalized {sum(len(issue[s]) for s in SECTION_LIMITS)} selected stories using {method}")


if __name__ == "__main__":
    main()

