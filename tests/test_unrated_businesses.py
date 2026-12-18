"""Tests for consistent handling of unrated new businesses across filter, sort and recommender (#46)."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import recommend
from test_business_api import BusinessApiCase

ROOT = Path(__file__).resolve().parents[1]


class UnratedBusinessConsistencyTests(BusinessApiCase):
    def test_rank_uses_single_neutral_constant_for_unrated_business(self):
        unrated = {
            "id": 1000, "name": "Yeni Kafe", "categoryId": 2, "categoryName": "Kafe",
            "latitude": 39.924, "longitude": 32.8458, "address": "Maltepe",
            "rating": None, "description": "", "amenities": ["wifi"],
        }
        same_at_neutral = {**unrated, "id": 1001, "name": "Nötr Kafe", "rating": recommend.UNRATED_NEUTRAL_RATING}
        higher = {**unrated, "id": 1002, "name": "Yüksek Kafe", "rating": 4.9}
        lower = {**unrated, "id": 1003, "name": "Düşük Kafe", "rating": 2.0}

        ranked = recommend.rank([lower, unrated, higher, same_at_neutral], {}, recommend.ANKARA_CENTER, [], False)
        scores = {item["business"]["id"]: item["score"] for item in ranked}
        self.assertEqual(scores[1000], scores[1001])
        self.assertGreater(scores[1002], scores[1000])
        self.assertGreater(scores[1000], scores[1003])

        unrated_candidate = next(item for item in ranked if item["business"]["id"] == 1000)
        self.assertTrue(unrated_candidate["isNew"])
        self.assertIn("yeni işletme", recommend.rule_reason(unrated_candidate).lower())

    def test_claude_payload_marks_new_unrated_business_explicitly(self):
        captured = {}

        class Messages:
            def create(self, **kwargs):
                captured.update(kwargs)
                text = json.dumps({"intro": "Merhaba", "recommendations": [{"businessId": 1000, "reason": "Yeni ve yakın"}]})
                return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])

        recommender = recommend.ClaudeRecommender(SimpleNamespace(beta=SimpleNamespace(messages=Messages())))
        candidates = [
            {"business": {"id": 1000, "name": "Yeni Kafe", "categoryName": "Kafe", "description": "", "address": "",
                          "rating": None, "amenities": ["wifi"]},
             "distanceKm": 0.2, "matchedAmenities": [], "campaigns": []},
            {"business": {"id": 1, "name": "Mavi Kafe", "categoryName": "Kafe", "description": "", "address": "",
                          "rating": 4.8, "amenities": ["wifi"]},
             "distanceKm": 0.4, "matchedAmenities": [], "campaigns": []},
        ]
        with patch.dict(os.environ, {"ONERSENE_AI": ""}):
            recommender.choose("kafe", candidates, True)

        sent = json.loads(captured["messages"][0]["content"])
        by_id = {item["businessId"]: item for item in sent["adaylar"]}
        self.assertIsNone(by_id[1000]["puan"])
        self.assertTrue(by_id[1000]["yeniIsletme"])
        self.assertEqual(by_id[1]["puan"], 4.8)
        self.assertFalse(by_id[1]["yeniIsletme"])
        self.assertIn("yeniIsletme", captured["system"])

    def test_discovery_filter_and_rating_sort_behavior(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        script = r"""
const fs = require("fs");
const vm = require("vm");
const code = fs.readFileSync("discovery.js", "utf8");
const noop = () => {};
const sandbox = {
    window: {
        OnerseneStore: {
            subscribe: noop, ready: () => Promise.resolve(), currentUser: () => null,
            getSaved: () => null, isHidden: () => false, isAvailable: () => true, statuses: { want: { icon: "bookmark" } }
        },
        OnerseneIcons: { icon: () => "" },
        DiscoveryMap: { create: () => ({ render: noop, selectBusiness: noop, showUser: noop, centerOn: noop, setMessage: noop, clear: noop }) },
        addEventListener: noop, matchMedia: () => ({ matches: true })
    },
    document: {
        getElementById: () => null,
        documentElement: { getAttribute: () => "light", setAttribute: noop, style: {} },
        addEventListener: noop,
        querySelector: () => null,
        querySelectorAll: () => []
    },
    location: { pathname: "/categories", search: "", origin: "http://127.0.0.1" },
    history: { state: {}, pushState: noop, replaceState: noop },
    URLSearchParams, URL, Map, Set, Number, Boolean, String, Array, Math, Promise
};
vm.runInNewContext(code, sandbox);
const fn = sandbox.window.OnerseneDiscovery.filterAndSortBusinesses;
const items = [
    { id: 1, name: "B Kafe", rating: 4.2, amenities: [] },
    { id: 2, name: "A Kafe", rating: 4.8, amenities: [] },
    { id: 1000, name: "Yeni Kafe", rating: null, amenities: [] },
    { id: 3, name: "C Kafe", rating: 3.5, amenities: [] }
];
const withNew = fn(items, { minRating: "4.5", includeNew: true, amenities: [] });
const withoutNew = fn(items, { minRating: "4.5", includeNew: false, amenities: [] });
const sorted = fn(items, { sort: "rating", includeNew: true, amenities: [] });
console.log(JSON.stringify({
    withNew: withNew.map(x => x.id),
    withoutNew: withoutNew.map(x => x.id),
    sorted: sorted.map(x => x.id)
}));
"""
        result = subprocess.run([node, "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        out = json.loads(result.stdout)
        # Rating >= 4.5 with includeNew=True keeps rated >= 4.5 AND unrated new business.
        self.assertEqual(out["withNew"], [2, 1000])
        # Rating >= 4.5 with includeNew=False excludes unrated business.
        self.assertEqual(out["withoutNew"], [2])
        # Sort by rating places rated descending, then unrated at the end (rendered in its own "Yeni" group).
        self.assertEqual(out["sorted"], [2, 1, 3, 1000])
