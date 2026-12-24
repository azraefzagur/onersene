"""Integration checks with a fresh database and the legacy catalog."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class AnkaraCatalogTests(unittest.TestCase):
    def check_mode(self, script):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, ONERSENE_DB=str(Path(tmp) / "test.db"),
                       ONERSENE_CATALOG="ankara", AI_PROVIDER="evren", ONERSENE_AI="off")
            subprocess.run([sys.executable, "-c", script], check=True, env=env,
                           cwd=Path(__file__).resolve().parents[1])

    def test_fresh_catalog(self):
        self.check_mode("""
import server, catalog
client = server.app.test_client()
assert client.get('/api/businesses').status_code == 200
places = catalog.all_businesses()
assert len(places) == len({b['id'] for b in places})
for cat, expected in [(1, 15), (2, 20), (7, 17), (8, 0), (9, 8), (10, 8)]:
    assert sum(b['categoryId'] == cat for b in places) == expected
assert not {'Mavi Kafe', 'Deniz Restaurant', 'Sahne Rıhtım'} & {b['name'] for b in places}
for bid in range(860,884):
    branch = catalog.get_business(bid)
    assert len(branch['schedule']) == 7 and branch['hoursSource'].startswith('https://')
    assert branch['categoryId'] == (1 if bid < 868 else 2 if bid < 876 else 7)
    assert 39.8 < branch['latitude'] < 40 and 32.7 < branch['longitude'] < 33
assert catalog.get_business(821)['name'] == 'Şelale Cafe'
assert 'otopark' in catalog.get_business(830)['description']
assert catalog.get_business(830)['rating'] is None
assert catalog.get_business(831)['phone'] == '0312 418 38 15'
assert not any(b['categoryId']==10 and b['id']<830 for b in places)
assert all(not catalog.menu_for(i) for i in range(821,838))
assert not any(c['businessId'] in range(821,838) for c in catalog.demo_campaigns())
assert catalog.get_business(803)['name'] == 'The Coffee Law'
assert len(catalog.menu_for(803)) > 0
assert sum(len(catalog.menu_for(i)) for i in range(801, 821)) == 144
offers = catalog.demo_campaigns()
assert len({c['id'] for c in offers}) == len(offers)
assert all(c['businessId'] in {b['id'] for b in places} for c in offers)
assert len(catalog.ANKARA_CAMPAIGNS) == 36
assert client.get('/api/businesses/803/extras').status_code == 200
""")

    def test_legacy_venues_not_duplicated(self):
        self.check_mode("""
import os, sqlite3
with sqlite3.connect(os.environ['ONERSENE_DB']) as db:
    db.execute('CREATE TABLE yerel20(slot INTEGER PRIMARY KEY, business_id INTEGER)')
import catalog
assert catalog.LEGACY_ANKARA
assert not catalog.ANKARA_CAMPAIGNS
assert not any(801 <= b['id'] <= 820 for b in catalog.DEMO_BUSINESSES)
""")
