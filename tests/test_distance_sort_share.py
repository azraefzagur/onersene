"""Tests for distance sorting and share button in discovery.js (Issue #94)."""

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class DistanceSortAndShareTests(unittest.TestCase):
    def test_distance_sort_orders_nearest_first_and_missing_coords_last(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const code = fs.readFileSync("discovery.js", "utf8");
const stubEl = {
    innerHTML: "",
    addEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
};
const sandbox = {
    window: {
        addEventListener() {},
        OnerseneIcons: { icon: () => "" },
        OnerseneStore: {
            subscribe() { return () => {}; },
            getSaved: () => null,
            isHidden: () => false,
            isAvailable: () => false,
            currentUser: () => null,
        },
        DiscoveryMap: { create: () => ({ render() {}, setMessage() {}, selectBusiness() {} }) },
    },
    document: {
        getElementById: () => stubEl,
        querySelector: () => null,
        querySelectorAll: () => [],
        addEventListener() {},
        documentElement: { setAttribute() {}, style: {} },
    },
    location: { pathname: "/categories", search: "?sort=distance", origin: "http://localhost:5050" },
    history: { pushState() {}, replaceState() {} },
    URLSearchParams,
    console,
};
sandbox.window.window = sandbox.window;
vm.runInNewContext(code, sandbox);
const { filterAndSortBusinesses } = sandbox.window.OnerseneDiscovery;
const ref = { latitude: 39.9208, longitude: 32.8541 };
const sample = [
    { id: 1, name: "Uzak Mekan", latitude: 39.98, longitude: 32.92, rating: 4.9, amenities: [] },
    { id: 2, name: "Konumsuz", latitude: null, longitude: null, rating: 4.8, amenities: [] },
    { id: 3, name: "Yakin Mekan", latitude: 39.921, longitude: 32.8545, rating: 4.1, amenities: [] },
    { id: 4, name: "Orta Mekan", latitude: 39.935, longitude: 32.86, rating: 4.5, amenities: [] },
];
const sorted = filterAndSortBusinesses(sample, { sort: "distance" }, { location: ref });
console.log(JSON.stringify(sorted.map(x => x.id)));
"""
        proc = subprocess.run(
            ["node", "-e", script],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(proc.stdout.strip()), [3, 4, 1, 2])

    def test_detail_page_has_share_button_and_fallback(self):
        source = (ROOT / "discovery.js").read_text(encoding="utf-8")
        self.assertIn('["distance", "En yakına göre"]', source)
        self.assertIn("data-share-business", source)
        self.assertIn("navigator.share", source)
        self.assertIn("navigator.clipboard", source)


if __name__ == "__main__":
    unittest.main()
