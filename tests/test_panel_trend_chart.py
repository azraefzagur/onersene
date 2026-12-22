"""Contract tests for the 7-day SVG trend chart on the business owner panel."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class PanelTrendChartTests(unittest.TestCase):
    def test_business_panel_renders_zero_dependency_svg_trend_chart(self):
        source = (ROOT / "business.js").read_text(encoding="utf-8")
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        self.assertIn("function trendChartHtml(", source)
        self.assertIn("data-trend-chart", source)
        self.assertIn("os-trend-svg", source)
        self.assertIn("trendChartHtml(d.views, d.recommended)", source)
        self.assertIn(".os-trend-line.is-views", css)
        self.assertIn(".os-trend-line.is-recs", css)


if __name__ == "__main__":
    unittest.main()
