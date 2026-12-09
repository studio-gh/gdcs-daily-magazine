import unittest

from automation.fetch_candidates import bounded_candidates, image_from_html, image_of
from automation.normalize_curation import beat_from, deterministic_issue, exclude_recent_ai, extract_json, magazine_worthy, validate_ai
from automation.render_site import render_issue, render_weekly, story_visual
import xml.etree.ElementTree as ET


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.candidates = [{"title": f"Figma motion system update {index}", "url": f"https://example.com/story-{index}", "publication": "Example Design", "feed": "Example Design", "category": "creative-tools" if index % 2 else "campaigns", "source_tier": 3, "published": "2026-10-06T10:00:00+00:00", "summary": "A concrete visual workflow update with editable components and motion rules."} for index in range(20)]

    def test_extracts_fenced_json(self):
        self.assertEqual(extract_json('```json\n{"date":"2026-10-06"}\n```')["date"], "2026-10-06")

    def test_fallback_is_unique_and_renderable(self):
        issue = deterministic_issue(self.candidates, "2026-10-06", False)
        urls = [story["url"] for key in ("top_stories", "campaigns", "inspiration") for story in issue[key]]
        self.assertEqual(len(urls), len(set(urls)))
        issue["generation_method"] = "test"
        issue["candidate_count"] = len(self.candidates)
        output = render_issue(issue)
        self.assertIn("Creative Studio Magazine", output)
        self.assertIn("feed.xml", output)

    def test_missing_story_images_use_quiet_editorial_panels(self):
        output = "".join(story_visual({"title": beat, "beat": beat}) for beat in (
            "Graphic design", "Motion + video", "Social + campaigns", "Tools + workflow"
        ))
        self.assertIn("visual-graphic-design", output)
        self.assertIn("visual-motion-video", output)
        self.assertIn("visual-social-campaigns", output)
        self.assertIn("visual-tools-workflow", output)
        self.assertIn("is-placeholder", output)
        self.assertNotIn("visual-word", output)
        self.assertNotIn("creative-intelligence-cover.png", output)

    def test_broken_source_image_reveals_panel_instead_of_cover(self):
        issue = deterministic_issue(self.candidates, "2026-10-06", False)
        issue["top_stories"][0]["image"] = "https://example.com/missing.jpg"
        output = render_issue(issue)
        self.assertIn("classList.add('is-placeholder');this.remove()", output)
        self.assertNotIn("this.onerror=null;this.src='assets/creative-intelligence-cover.png'", output.split('<section class="visual-front', 1)[1])

    def test_ai_output_rejects_unknown_urls(self):
        story = {"title": "Invented", "url": "https://invalid.example/story", "summary": "x", "why": "x", "practical": "x", "fingerprint": "x", "company": "x", "flag": "x"}
        issue = {"top_stories": [story], "campaigns": [], "inspiration": [], "watchlist": []}
        self.assertIsNone(validate_ai(issue, self.candidates, "2026-10-06"))

    def test_extracts_feed_image(self):
        node = ET.fromstring('<item><description><![CDATA[<p>Story</p><img src="https://example.com/art.jpg">]]></description></item>')
        self.assertEqual(image_of(node, node.find("description").text), "https://example.com/art.jpg")

    def test_extracts_article_preview_image(self):
        markup = '<meta property="og:image" content="https://example.com/preview.jpg">'
        self.assertEqual(image_from_html(markup), "https://example.com/preview.jpg")

    def test_assigns_creative_beats(self):
        self.assertEqual(beat_from({"title": "A kinetic title sequence", "category": "motion-video"}), "Motion + video")
        self.assertEqual(beat_from({"title": "A new typeface", "category": "graphic-design"}), "Graphic design")

    def test_rejects_generic_technology_filler(self):
        generic = {"title": "A new phone gets a discount", "summary": "Consumer electronics sale", "category": "creative-technology", "feed": "The Verge"}
        visual = {"title": "A new motion identity for a global brand", "summary": "A kinetic typography system", "category": "motion-video", "feed": "Example"}
        self.assertFalse(magazine_worthy(generic))
        self.assertTrue(magazine_worthy(visual))

    def ai_samples(self):
        from copy import deepcopy
        template = deepcopy(self.candidates[0])
        cases = [
            ("Nano Banana 3 brings new image tools to Gemini", "https://blog.google/nano-banana", "2026-10-06"),
            ("Bringing Nano Banana 3 to Google Flow", "https://blog.google/flow-nano-banana", "2026-10-06"),
            ("Design with your team live on the Figma canvas inside ChatGPT", "https://figma.com/release", "2026-10-01"),
            ("Meet Muse: Your Personal AI Agent, Now in the EU", "https://about.fb.com/muse-rollout", "2026-10-05"),
        ]
        return [{**template, "title": title, "url": url, "published": day + "T09:00:00+00:00",
                 "source_tier": 1, "primary_source": True} for title, url, day in cases]

    def test_ai_has_reserved_coverage_and_no_repeat_launches(self):
        samples = self.ai_samples()
        general = [{**self.candidates[i % 20], "title": f"Design system release {i}",
                    "url": f"https://example.com/design-{i}"} for i in range(65)]
        candidates = bounded_candidates(general + samples, 60)
        issue = deterministic_issue(candidates, "2026-10-06", False)
        urls = {a["url"] for a in issue["ai_creativity"]}
        self.assertEqual(len(urls), 3)
        self.assertIn(samples[2]["url"], urls)
        self.assertIn(samples[3]["url"], urls)
        for group in ("top_stories", "campaigns", "inspiration"):
            self.assertTrue(urls.isdisjoint(story["url"] for story in issue[group]))
        page = render_issue(issue)
        self.assertIn('href="#ai-creativity"', page)
        self.assertIn('id="ai-creativity"', page)
        self.assertIn("Why it matters:", page)
        self.assertIn('datetime="2026-10-01"', page)

    def test_ai_desk_remains_visible_and_empty_without_verified_news(self):
        stale = {**self.ai_samples()[0], "published": "2026-09-10"}
        generic = {**self.candidates[0], "title": "AI data centers expand",
                   "summary": "AI infrastructure and power grid news"}
        issue = deterministic_issue(self.candidates + [stale, generic], "2026-10-06", False)
        self.assertEqual(issue["ai_creativity"], [])
        self.assertIn("No verified creative AI update", render_issue(issue))

    def test_model_omission_does_not_skip_the_desk(self):
        samples = self.ai_samples()
        draft = deterministic_issue(self.candidates, "2026-10-06", False)
        draft["top_stories"].insert(0, {**draft["top_stories"][0], "url": samples[0]["url"]})
        draft.pop("ai_creativity", None)
        validated = validate_ai(draft, self.candidates + samples, "2026-10-06")
        self.assertIsNotNone(validated)
        self.assertEqual(len(validated["ai_creativity"]), 3)
        self.assertNotIn(samples[0]["url"], [story["url"] for story in validated["top_stories"]])

    def test_recently_published_ai_event_does_not_repeat(self):
        samples = self.ai_samples()
        seen = {"issues": [{"date": "2026-10-05", "stories": [
            {"url": samples[0]["url"], "ai_event": "nano-banana-3"}
        ]}]}
        remaining = exclude_recent_ai(samples, seen, "2026-10-06")
        self.assertEqual([item["url"] for item in remaining], [samples[2]["url"], samples[3]["url"]])

    def test_weekly_uses_editorial_layout(self):
        issue = deterministic_issue(self.candidates, "2026-10-09", True)
        output = render_weekly(issue["weekly_issue"], issue["date"])
        self.assertIn("lead-story", output)
        self.assertIn("moodboard-grid", output)
        self.assertIn("department-list", output)


if __name__ == "__main__":
    unittest.main()
