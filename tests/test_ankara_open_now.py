"""Tests for accurate Ankara opening hours, overnight/weekend schedules, unknown handling,
and map/category Open Now filter consistency (#149)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AnkaraOpenNowTests(unittest.TestCase):
    def run_ankara_check(self, script):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(
                os.environ,
                ONERSENE_DB=str(Path(tmp) / "test.db"),
                ONERSENE_CATALOG="ankara",
                AI_PROVIDER="evren",
                ONERSENE_AI="off",
            )
            result = subprocess.run(
                [sys.executable, "-c", script],
                check=True,
                capture_output=True,
                text=True,
                env=env,
                cwd=ROOT,
            )
            return result.stdout

    def test_ankara_catalog_weekday_weekend_overnight_and_unknown_schedules(self):
        self.run_ankara_check("""
from datetime import datetime
from unittest.mock import patch
import catalog, hours, server

def ist(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=hours.istanbul_tz())

places = {b['id']: b for b in catalog.all_businesses()}
# Markets (951-959) all have validated structured schedules now
for mid in range(951, 960):
    assert hours.schedule_for(places[mid]) is not None, f'Missing schedule for market {mid}'

# Weekday vs weekend differences:
# 956 Kızılay Başkent Market: Mon-Fri 08:00-19:00, Sat 08:00-18:00, Sun 09:00-18:00
assert hours.open_status(places[956], now=ist(2026, 12, 18, 18, 30))['isOpen'] is True   # Fri 18:30
assert hours.open_status(places[956], now=ist(2026, 12, 19, 18, 30))['isOpen'] is False  # Sat 18:30

# 843 World Body Gym & 830 Bilim Kırtasiye: open Wed 14:00, closed Sun 14:00
assert hours.open_status(places[843], now=ist(2026, 12, 16, 14, 0))['isOpen'] is True
assert hours.open_status(places[843], now=ist(2026, 12, 20, 14, 0))['isOpen'] is False
assert hours.open_status(places[830], now=ist(2026, 12, 16, 14, 0))['isOpen'] is True
assert hours.open_status(places[830], now=ist(2026, 12, 20, 14, 0))['isOpen'] is False

# 829 Divan Pastanesi Kızılay: Sat 20:00 open, Sun 20:00 closed (closes 19:00 Sun)
assert hours.open_status(places[829], now=ist(2026, 12, 19, 20, 0))['isOpen'] is True
assert hours.open_status(places[829], now=ist(2026, 12, 20, 20, 0))['isOpen'] is False

# Overnight & 24h at Sunday 00:30 (2026-12-20 is Sunday)
sun_night = ist(2026, 12, 20, 0, 30)
assert hours.open_status(places[818], now=sun_night)['isOpen'] is True   # Göksu Sat 11:00-01:00
assert hours.open_status(places[807], now=sun_night)['isOpen'] is True   # Kahveci Hacıbaba Sat 08:00-01:00
assert hours.open_status(places[825], now=sun_night)['isOpen'] is True   # Simit Dünyası 06:30-01:00
assert hours.open_status(places[824], now=sun_night)['isOpen'] is True   # Tuğba Sakarya 24h
assert hours.open_status(places[810], now=sun_night)['isOpen'] is False  # Arabica closes at 00:00

# Unknown schedules (appointment/club-based gyms 841, 842)
for uid in (841, 842):
    st = hours.open_status(places[uid], now=ist(2026, 12, 16, 14, 0))
    assert st['state'] == 'unknown' and st['isOpen'] is None and st['label'] == 'Saat bilgisi yok'

# API ?open=1 matches /api/businesses/open-status exactly and excludes unknown & closed
client = server.app.test_client()
with patch('hours.now_istanbul', return_value=sun_night):
    statuses = client.get('/api/businesses/open-status').get_json()
    open_list = client.get('/api/businesses?open=1').get_json()
    expected_ids = sorted(int(k) for k, v in statuses.items() if v['isOpen'] is True)
    actual_ids = sorted(b['id'] for b in open_list)
    assert actual_ids == expected_ids
    assert {818, 807, 825, 824}.issubset(set(actual_ids))
    assert 841 not in actual_ids and 842 not in actual_ids
    assert 810 not in actual_ids
""")

    @unittest.skipUnless(shutil.which("node"), "node is required for frontend filter consistency check")
    def test_map_and_categories_open_now_filter_produce_identical_ids(self):
        # Export a live Ankara snapshot from Python at Sunday 00:30 and verify
        # discovery.js filterMapBusinesses('open') == filterAndSortBusinesses({openOnly: true}) == API ?open=1
        snapshot = self.run_ankara_check("""
import json
from datetime import datetime
from unittest.mock import patch
import hours, server

sun_night = datetime(2026, 12, 20, 0, 30, tzinfo=hours.istanbul_tz())
client = server.app.test_client()
with patch('hours.now_istanbul', return_value=sun_night):
    businesses = client.get('/api/businesses').get_json()
    statuses = client.get('/api/businesses/open-status').get_json()
    api_open_ids = sorted(b['id'] for b in client.get('/api/businesses?open=1').get_json())
print(json.dumps({'businesses': businesses, 'statuses': statuses, 'apiOpenIds': api_open_ids}))
""")
        payload = json.loads(snapshot)
        js = f"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync({json.dumps(str(ROOT / 'discovery.js'))}, 'utf8');
const data = JSON.parse(fs.readFileSync(0, 'utf8'));
const stubEl = {{
  innerHTML: '',
  addEventListener() {{}},
  querySelector() {{ return null; }},
  querySelectorAll() {{ return []; }},
}};
const sandbox = {{
  window: {{
    addEventListener() {{}},
    matchMedia: () => ({{ matches: false }}),
    OnerseneIcons: {{ icon: () => '' }},
    OnerseneStore: {{
      statuses: {{ want: {{ icon: 'bookmark' }} }},
      subscribe() {{ return () => {{}}; }},
      getSaved: () => null,
      isHidden: () => false,
      isAvailable: () => true,
      currentUser: () => null,
    }},
    DiscoveryMap: {{ create: () => ({{ render() {{}}, setMessage() {{}}, selectBusiness() {{ return false; }} }}) }},
  }},
  document: {{
    hidden: false,
    addEventListener() {{}},
    querySelector: () => null,
    querySelectorAll: () => [],
    getElementById: () => stubEl,
    documentElement: {{ getAttribute: () => 'light', setAttribute() {{}}, style: {{}} }},
  }},
  location: {{ pathname: '/', search: '', origin: 'http://127.0.0.1:5050' }},
  history: {{ state: {{}}, pushState() {{}}, replaceState() {{}} }},
  URL,
  URLSearchParams,
  setInterval: undefined,
  console,
}};
sandbox.window.window = sandbox.window;
vm.runInNewContext(code, sandbox);
const api = sandbox.window.OnerseneDiscovery;
const getOpenStatus = id => data.statuses[String(id)] || null;
const mapOpenIds = api.filterMapBusinesses(data.businesses, 'open', {{ getOpenStatus }}).map(b => b.id).sort((a, b) => a - b);
const catOpenIds = api.filterAndSortBusinesses(data.businesses, {{ openOnly: true }}, {{ getOpenStatus }}).map(b => b.id).sort((a, b) => a - b);
console.log(JSON.stringify({{ mapOpenIds, catOpenIds }}));
"""
        proc = subprocess.run(
            ["node", "-e", js],
            input=snapshot,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        out = json.loads(proc.stdout)
        self.assertEqual(out["mapOpenIds"], payload["apiOpenIds"])
        self.assertEqual(out["catOpenIds"], payload["apiOpenIds"])
        self.assertEqual(out["mapOpenIds"], out["catOpenIds"])
        self.assertGreater(len(out["mapOpenIds"]), 0)


if __name__ == "__main__":
    unittest.main()
