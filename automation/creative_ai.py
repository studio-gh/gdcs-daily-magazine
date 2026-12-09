"""Shared relevance rules for the magazine's creative-AI desk."""

from __future__ import annotations

import re


# Product terms with a clear visual-creation use, even in a terse headline.
VISUAL_AI_PRODUCTS = re.compile(
    r"\b(?:nano banana|adobe firefly|midjourney|stable diffusion|google flow|"
    r"imagen \d|veo \d|ideogram|luma dream machine|runway gen[- ]?\d|"
    r"figma(?:’s|'s)? (?:ai|agent)|claude (?:design|slides)|"
    r"canva (?:cora|magic layers)|microsoft designer)\b",
    re.I,
)
AI_TERMS = re.compile(
    r"\b(?:ai|generative|chatgpt|codex|gemini|claude|copilot|sora|runway|krea|"
    r"machine learning|image model|video model|diffusion model|"
    r"image generator|video generator|prompt[- ]to[- ](?:image|video|design))\b",
    re.I,
)
DESIGN_WORK = re.compile(
    r"\b(?:figma|canva|adobe|photoshop|illustrator|indesign|typography|typeface|"
    r"illustration|designers?|design (?:team|system|tool|workflow|canvas|file)|"
    r"visual(?:s| assets?| design| identity| workflows?)|art direction|"
    r"image (?:generation|editing|generator|model)|video (?:generation|editing|generator|model)|"
    r"(?:generat\w+|edit\w+) (?:an? |the |multiple |up to \w+ )?(?:images?|videos?|graphics?)|"
    r"creative (?:teams?|workflows?|tools?|work|direction|production|professionals?)|"
    r"storyboard(?:s|ing)?|animation|motion graphics|graphic design|vfx|"
    r"campaign assets?|presentations?|slide decks?|slides (?:in beta|from a template)|editable (?:layers?|designs?))\b",
    re.I,
)
NONEDITORIAL = re.compile(
    r"/(?:deals?|shopping|buy)(?:/|$)|\b(?:black friday|cyber monday|"
    r"coupon code|promo code|save (?:up to )?\$\d+|\$\d+ off|"
    r"now \$\d+|holiday gift guide)\b",
    re.I,
)
MUSE = re.compile(r"\b(?:meta(?:’s|'s)? muse|muse from meta|muse spark|meet muse)\b", re.I)
MUSE_AVAILABILITY = re.compile(
    r"\b(?:roll(?:s|ed|ing)?[ -]out|available|availability|launche?[sd]?|launching|"
    r"expands?|expanding|arrives?|introducing|chega|agora|now in|countries|markets)\b",
    re.I,
)
CURRENT_CHANGE = re.compile(
    r"\b(?:new|launch\w*|roll(?:s|ed|ing)?[ -]out|release\w*|update\w*|"
    r"introduc\w*|announc\w*|available|creat\w*|edit\w*|generat\w*|"
    r"design\w*|integrat\w*|canvas|workflow|technique|study)\b",
    re.I,
)
CLAUDE_MODEL_NAME = re.compile(r"\bclaude (?:sonnet|opus|haiku|fable|mythos|duet)\s+v?\d", re.I)
INFRA_ONLY = re.compile(
    r"\b(?:data cent(?:er|re)s?|power grid|gpu pricing|earnings|stock price|"
    r"funding round|benchmark scores?|policy makers|policymakers)\b",
    re.I,
)


def creative_ai_candidate(item: dict) -> bool:
    """Require an identifiable visual application or a relevant product launch."""
    title = str(item.get("title") or item.get("source_title") or "")
    summary = str(item.get("summary") or "")
    url = str(item.get("url") or "")
    publication = str(item.get("publication") or item.get("source") or item.get("feed") or "")
    narrative = f"{title} {summary}"
    if not title or NONEDITORIAL.search(f"{title} {url}") or INFRA_ONLY.search(title):
        return False
    if CLAUDE_MODEL_NAME.search(title) and not DESIGN_WORK.search(title):
        return False
    is_muse = bool(MUSE.search(narrative) or (re.search(r"\bmuse\b", title, re.I) and re.search(r"\bmeta\b", publication, re.I)))
    if is_muse and (MUSE_AVAILABILITY.search(title) or DESIGN_WORK.search(title)):
        return True
    if VISUAL_AI_PRODUCTS.search(title):
        return bool(CURRENT_CHANGE.search(title) or DESIGN_WORK.search(narrative) or re.search(r"\b(?:nano banana|veo|imagen)\s+(?:pro|\d)", title, re.I))
    # A description alone is not enough: news aggregators often repeat brand
    # names in footers or promotion; one of the two signals must be headline-level.
    return bool(
        AI_TERMS.search(narrative) and DESIGN_WORK.search(narrative)
        and (AI_TERMS.search(title) or DESIGN_WORK.search(title))
    )


def creative_ai_event_key(item: dict) -> str | None:
    """Group clearly named launches covered across several sources or surfaces."""
    title = str(item.get("title") or item.get("source_title") or "").lower()
    summary = str(item.get("summary") or "").lower()
    banana = re.search(r"\bnano banana\s+(\d+(?:\.\d+)?|pro)\b", title)
    if banana:
        return f"nano-banana-{banana[1]}"
    if re.search(r"\bclaude design\b", title) and re.search(r"\b(?:moved|standalone|clos(?:e|es|ing)|migrat\w*)\b", title):
        return "claude-design-moves-into-claude"
    if re.search(r"\bfigma(?:’s|'s)? agent\b", title) and re.search(r"\bvideos?\b", title) and re.search(r"\b(?:attach\w*|upload\w*|reference\w*)\b", title):
        return "figma-agent-video-reference"
    if re.search(r"\bfigma\b", title) and re.search(r"\bchatgpt\b", title) and re.search(r"\b(?:canvas|live|inside|design)\b", title):
        return "figma-design-in-chatgpt"
    if (MUSE.search(f"{title} {summary}") or ('muse' in title and 'meta' in str(item.get("publication", "")).lower())) and MUSE_AVAILABILITY.search(title):
        if re.search(r"\b(?:eu|european union|união europeia)\b", title):
            return "meta-muse-eu-rollout"
        if re.search(r"\b(?:brazil|brasil)\b", title):
            return "meta-muse-brazil-rollout"
    return None
