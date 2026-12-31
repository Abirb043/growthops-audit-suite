"""Unit tests for GrowthOps Audit & Analytics Suite."""

import os
import tempfile
import unittest

from growthops.analytics import (
    CampaignRow,
    Journey,
    compare_all_models,
    compute_attribution,
    compute_campaign_kpis,
    load_campaigns,
    load_journeys,
    optimize_budget,
)
from growthops.auditor import audit_html, audit_target
from growthops.reporter import write_analytics_reports, write_audit_reports


class TestAuditor(unittest.TestCase):
    def test_clean_html_scores_high(self) -> None:
        html = """<!DOCTYPE html>
        <html lang="en">
        <head>
          <meta charset="UTF-8">
          <meta name="viewport" content="width=device-width, initial-scale=1.0">
          <title>GrowthOps Consulting — Technical SEO &amp; Cloud</title>
          <meta name="description" content="Enterprise IT consulting and data-driven digital marketing services engineered to accelerate qualified pipeline and conversion rates.">
          <link rel="canonical" href="https://example.com/">
          <meta property="og:title" content="GrowthOps Consulting">
          <script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization"}</script>
        </head>
        <body>
          <main>
            <h1>Technical IT Consulting</h1>
            <h2>Core Capabilities</h2>
            <img src="hero.webp" alt="Consulting dashboard" width="800" height="450" loading="lazy">
            <a href="/contact">Contact Us</a>
          </main>
        </body>
        </html>"""
        report = audit_html(
            html,
            target="https://example.com/",
            is_url=True,
            headers={
                "strict-transport-security": "max-age=31536000",
                "content-security-policy": "default-src 'self'",
                "x-content-type-options": "nosniff",
                "x-frame-options": "DENY",
                "referrer-policy": "strict-origin-when-cross-origin",
            },
            ttfb_ms=210.0,
        )
        self.assertEqual(report.overall_score, 100)
        self.assertEqual(report.scores["Security"], 100)
        self.assertEqual(len(report.findings), 0)

    def test_sample_site_flags_expected_issues(self) -> None:
        sample = os.path.join("data", "sample_site.html")
        report = audit_target(sample)
        titles = {f.title for f in report.findings}
        self.assertIn("Missing meta description", titles)
        self.assertIn("Missing canonical URL tag", titles)
        self.assertIn("Images missing alt text", titles)
        self.assertIn("No JSON-LD structured data detected", titles)
        self.assertIsNone(report.scores["Security"])

    def test_report_writers(self) -> None:
        sample = os.path.join("data", "sample_site.html")
        report = audit_target(sample)
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_audit_reports(report, tmp)
            for p in paths.values():
                self.assertTrue(os.path.exists(p))
                self.assertGreater(os.path.getsize(p), 0)


class TestAnalytics(unittest.TestCase):
    def test_attribution_models_conserve_revenue(self) -> None:
        journeys = [
            Journey("1", ["SEO", "Paid Search", "Email"], 1000.0, [14, 7, 0]),
            Journey("2", ["LinkedIn", "SEO"], 500.0, [5, 0]),
        ]
        all_models = compare_all_models(journeys)
        for model_name, channels in all_models.items():
            total_rev = sum(v["revenue"] for v in channels.values())
            self.assertAlmostEqual(total_rev, 1500.0, places=1, msg=f"Revenue mismatch in {model_name}")

        ft = compute_attribution(journeys, model="first_touch")
        self.assertAlmostEqual(ft["SEO"]["revenue"], 1000.0, places=2)
        lt = compute_attribution(journeys, model="last_touch")
        self.assertAlmostEqual(lt["Email"]["revenue"], 1000.0, places=2)

    def test_campaign_kpis_and_optimizer(self) -> None:
        row = CampaignRow("Paid Search", spend=1000, impressions=10000, clicks=500, conversions=25, revenue=5000, gross_margin=0.8, avg_retention_months=8)
        kpis = compute_campaign_kpis(row)
        self.assertAlmostEqual(kpis.ctr_pct, 5.0)
        self.assertAlmostEqual(kpis.cvr_pct, 5.0)
        self.assertAlmostEqual(kpis.roas, 5.0)
        self.assertAlmostEqual(kpis.break_even_roas, 1.25)

        campaigns = load_campaigns(os.path.join("data", "sample_campaigns.csv"))
        journeys = load_journeys(os.path.join("data", "sample_journeys.csv"))
        plan, proj_rev = optimize_budget(campaigns, total_budget=30000)
        self.assertAlmostEqual(sum(float(p["recommended_spend"]) for p in plan), 30000.0, places=1)
        self.assertGreater(proj_rev, 0)

        with tempfile.TemporaryDirectory() as tmp:
            paths = write_analytics_reports(
                compare_all_models(journeys),
                [compute_campaign_kpis(c) for c in campaigns],
                plan,
                proj_rev,
                tmp,
            )
            for p in paths.values():
                self.assertTrue(os.path.exists(p))


if __name__ == "__main__":
    unittest.main()
