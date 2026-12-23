import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class GymCatalogTests(unittest.TestCase):
    def test_ankara_gyms(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, ONERSENE_CATALOG="ankara", ONERSENE_AI="off",
                       ONERSENE_DB=str(Path(tmp) / "test.db"))
            subprocess.run([sys.executable, "-c", """
import catalog, server
places = catalog.all_businesses()
gyms = [b for b in places if b['categoryId'] == 11]
assert len(gyms) == len({b['phone'] for b in gyms}) == 11
assert {b['id'] for b in gyms} == set(range(838, 849))
assert all('Ankara' in b['address'] for b in gyms)
assert catalog.get_business(842)['rating'] is None
assert not any(c['businessId'] in set(range(50,56)) | set(range(838,849))
               for c in catalog.demo_campaigns())
r = server.app.test_client().get('/api/businesses')
assert r.status_code == 200 and 'Massfit' in r.get_data(as_text=True)
print(len(places), 'işletme,', len(gyms), 'spor salonu')
"""], env=env, check=True, cwd=Path(__file__).resolve().parents[1])
