"""Tests for map marker popup, dark theme vector style sync, and dynamic map filter chips (Issue #101)."""

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class MapEnhancementsTests(unittest.TestCase):
    def test_discovery_map_popup_lifecycle_and_theme_style_sync(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const code = fs.readFileSync("discovery-map.js", "utf8");

let currentThemeAttr = "dark";
const styleCalls = [];
const popupLog = [];
let lastPopup = null;

function FakeMap(opts) {
    this.opts = opts;
    this.zoom = opts.zoom || 12.5;
    this.handlers = {};
    styleCalls.push({ init: opts.style });
}
FakeMap.prototype.on = function(ev, fn) { this.handlers[ev] = fn; };
FakeMap.prototype.getZoom = function() { return this.zoom; };
FakeMap.prototype.project = function(ll) { return { x: ll[0] * 1000, y: ll[1] * 1000 }; };
FakeMap.prototype.flyTo = function(opts) { if (opts.zoom) this.zoom = opts.zoom; };
FakeMap.prototype.setStyle = function(url) { styleCalls.push({ setStyle: url }); };
FakeMap.prototype.remove = function() {};

function FakeMarker(opts) {
    this.el = opts && opts.element;
}
FakeMarker.prototype.setLngLat = function(ll) { this.lngLat = ll; return this; };
FakeMarker.prototype.addTo = function() { return this; };
FakeMarker.prototype.remove = function() {};

function FakePopup(opts) {
    this.opts = opts;
    this.listeners = {};
    this.removed = false;
    lastPopup = this;
}
FakePopup.prototype.setLngLat = function(ll) { this.lngLat = ll; return this; };
FakePopup.prototype.setHTML = function(html) {
    this.html = html;
    popupLog.push({ html });
    return this;
};
FakePopup.prototype.on = function(ev, fn) { this.listeners[ev] = fn; return this; };
FakePopup.prototype.addTo = function() { this.added = true; return this; };
FakePopup.prototype.remove = function() {
    this.removed = true;
    if (this.listeners.close) this.listeners.close();
};

function makeEl() {
    const classes = new Set();
    return {
        className: "",
        innerHTML: "",
        textContent: "",
        hidden: false,
        title: "",
        setAttribute() {},
        addEventListener() {},
        classList: {
            add(... items) { items.forEach(x => classes.add(x)); },
            toggle(name, on) { if (on) classes.add(name); else classes.delete(name); },
            contains(name) { return classes.has(name); },
        },
    };
}

const containerEl = makeEl();
const messageEl = makeEl();
const sandbox = {
    window: {
        OnerseneIcons: { icon: () => "<svg></svg>" },
        maplibregl: { Map: FakeMap, Marker: FakeMarker, Popup: FakePopup },
    },
    document: {
        documentElement: { getAttribute: name => (name === "data-theme" ? currentThemeAttr : null) },
        getElementById: id => (id === "discovery-map" ? containerEl : id === "discovery-map-message" ? messageEl : null),
        createElement: () => makeEl(),
    },
    console,
};
sandbox.window.window = sandbox.window;
vm.runInNewContext(code, sandbox);

const DM = sandbox.window.DiscoveryMap;
const instance = DM.create();
const items = [
    { id: 1, name: "Mavi Kafe", latitude: 39.9281, longitude: 32.8555 },
    { id: 2, name: "Gece Eczanesi", latitude: 39.9210, longitude: 32.8410 },
];
let dismissed = 0;
let version = 1;
const handlers = {
    getPopupHtml: b => `<div data-v="${version}">${b.name}</div>`,
    onDismiss: () => { dismissed += 1; },
};

instance.render(items, handlers);
const opened = instance.selectBusiness(items[0]);
const hasAfterSelect = instance.hasPopup();

version = 2;
instance.updatePopup(items[0]);
const updatedHtml = lastPopup.html;

instance.setTheme("light");
instance.setTheme("dark");

// User clicks close button on popup (simulate MapLibre firing close event directly)
lastPopup.listeners.close();
const hasAfterUserClose = instance.hasPopup();

// Select again, then filter out business #1 via setBusinesses -> popup must close without calling onDismiss
instance.selectBusiness(items[0]);
const dismissedBeforeFilter = dismissed;
instance.setBusinesses([items[1]], handlers);
const hasAfterFilterOut = instance.hasPopup();

console.log(JSON.stringify({
    lightUrl: DM.styleForTheme("light"),
    darkUrl: DM.styleForTheme("dark"),
    styleCalls,
    opened,
    hasAfterSelect,
    updatedHtml,
    hasAfterUserClose,
    dismissedAfterUserClose: dismissedBeforeFilter,
    dismissedAfterFilterOut: dismissed,
    hasAfterFilterOut,
}));
"""
        proc = subprocess.run(
            ["node", "-e", script],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=True,
        )
        result = json.loads(proc.stdout.strip())
        self.assertEqual(result["lightUrl"], "https://tiles.openfreemap.org/styles/positron")
        self.assertEqual(result["darkUrl"], "https://tiles.openfreemap.org/styles/dark")
        self.assertEqual(
            result["styleCalls"],
            [
                {"init": "https://tiles.openfreemap.org/styles/dark"},
                {"setStyle": "https://tiles.openfreemap.org/styles/positron"},
                {"setStyle": "https://tiles.openfreemap.org/styles/dark"},
            ],
        )
        self.assertTrue(result["opened"])
        self.assertTrue(result["hasAfterSelect"])
        self.assertEqual(result["updatedHtml"], '<div data-v="2">Mavi Kafe</div>')
        self.assertFalse(result["hasAfterUserClose"])
        self.assertEqual(result["dismissedAfterUserClose"], 1)
        self.assertEqual(result["dismissedAfterFilterOut"], 1)
        self.assertFalse(result["hasAfterFilterOut"])

    def test_dynamic_map_filters_and_popup_card_html(self):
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
        OnerseneIcons: { icon: name => `<i data-icon="${name}"></i>` },
        OnerseneStore: {
            statuses: { want: { icon: "bookmark" } },
            subscribe() { return () => {}; },
            getSaved: () => null,
            isHidden: () => false,
            isAvailable: () => true,
            currentUser: () => null,
        },
        DiscoveryMap: { create: () => ({ render() {}, setMessage() {}, selectBusiness() { return false; } }) },
    },
    document: {
        getElementById: () => stubEl,
        querySelector: () => null,
        querySelectorAll: () => [],
        addEventListener() {},
        documentElement: { getAttribute: () => "light", setAttribute() {}, style: {} },
    },
    location: { pathname: "/", search: "", origin: "http://localhost:5050" },
    history: { pushState() {}, replaceState() {} },
    URLSearchParams,
    console,
};
sandbox.window.window = sandbox.window;
vm.runInNewContext(code, sandbox);

const { filterMapBusinesses, buildMapFilterItems, renderMapPopupHtml } = sandbox.window.OnerseneDiscovery;
const categories = [
    { id: 1, name: "Restoran", mapIcon: "restaurant" },
    { id: 2, name: "Kafe", mapIcon: "coffee" },
    { id: 8, name: "Eczane", mapIcon: "medical" },
    { id: 9, name: "Fırın", mapIcon: "store" },
];
const sample = [
    { id: 10, name: "Mavi <Kafe>", categoryId: 2, categoryName: "Kafe", address: "Maltepe, Çankaya", latitude: 39.924, longitude: 32.846, rating: 4.8, verified: true },
    { id: 11, name: "Nöbetçi Eczane", categoryId: 8, categoryName: "Eczane", address: "Kızılay, Çankaya", latitude: 39.921, longitude: 32.854, rating: null, verified: false },
    { id: 12, name: "Sıcak Fırın", categoryId: 9, categoryName: "Fırın", address: "Bahçelievler, Çankaya", latitude: 39.922, longitude: 32.830, rating: 4.5, verified: false },
];
const opts = {
    hasCampaign: id => id === 10,
    getOpenStatus: id => ({ 10: { isOpen: true }, 11: { isOpen: true }, 12: { isOpen: false } })[id],
};

const pills = buildMapFilterItems(categories, sample);
const popupHtml = renderMapPopupHtml(sample[0]);
console.log(JSON.stringify({
    allIds: filterMapBusinesses(sample, "", opts).map(x => x.id),
    openIds: filterMapBusinesses(sample, "open", opts).map(x => x.id),
    campaignIds: filterMapBusinesses(sample, "campaign", opts).map(x => x.id),
    pharmacyIds: filterMapBusinesses(sample, "8", opts).map(x => x.id),
    pillKeys: pills.map(p => p.key),
    pillCounts: Object.fromEntries(pills.map(p => [p.key, p.count])),
    popupHtml,
}));
"""
        proc = subprocess.run(
            ["node", "-e", script],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=True,
        )
        out = json.loads(proc.stdout.strip())
        self.assertEqual(out["allIds"], [10, 11, 12])
        self.assertEqual(out["openIds"], [10, 11])
        self.assertEqual(out["campaignIds"], [10])
        self.assertEqual(out["pharmacyIds"], [11])
        self.assertEqual(out["pillKeys"], ["", "open", "campaign", "1", "2", "8", "9"])
        self.assertEqual(out["pillCounts"][""], 3)
        self.assertEqual(out["pillCounts"]["1"], 0)
        self.assertEqual(out["pillCounts"]["2"], 1)
        self.assertEqual(out["pillCounts"]["8"], 1)
        self.assertEqual(out["pillCounts"]["9"], 1)

        popup_html = out["popupHtml"]
        self.assertIn("Mavi &lt;Kafe&gt;", popup_html)
        self.assertNotIn("<Kafe>", popup_html)
        self.assertIn('href="/business-detail?id=10"', popup_html)
        self.assertIn('data-visit-directions="10"', popup_html)
        self.assertIn('data-save-id="10"', popup_html)
        self.assertIn("Doğrulanmış", popup_html)

    def test_dark_theme_no_longer_inverts_map_canvas_with_css_filter(self):
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        self.assertNotIn("#discovery-map canvas", css)
        self.assertIn(".discovery-map-popup", css)
        self.assertIn(".map-popup-card", css)
        self.assertIn(".map-filter-count", css)


if __name__ == "__main__":
    unittest.main()
