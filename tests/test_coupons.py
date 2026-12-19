from datetime import timedelta
from unittest.mock import patch
from test_business_api import BusinessApiCase, PASSWORD
from storage import utc_now, connect


class CouponTests(BusinessApiCase):
    def setUp(self):
        super().setUp()
        self.shop = self.register("shop@example.com", role="business")
        self.create_business(self.shop)
        self.reader = self.register("reader@example.com")
        self.cid = self.call("POST", "/api/my/campaigns", {"title":"Çay", "totalLimit":2},
                             client=self.shop, expect=201)[1]["id"]
        self.url = f"/api/campaigns/{self.cid}/redeem"
        self.verify = "/api/my/redemptions/verify"
        self.ticket = self.post(self.url, self.reader)
        self.code = {"code":self.ticket["code"]}
        self.use = "/api/my/redemptions/" + self.ticket["code"] + "/use"

    def post(self, path, who, status=200, body=None):
        return self.call("POST", path, body or {}, client=who, expect=status)[1]

    def approve(self):
        self.post(self.verify, self.shop, 200, self.code)
        path = "/api/me/coupons/" + str(self.ticket["id"])
        self.post(path, self.shop, 404)
        self.post(path, self.reader, 200, self.get(path, self.reader))

    def test_expiry(self):
        self.assertRegex(self.ticket["code"], r"^ONR-[A-HJ-NP-Z2-9]{7}$")
        self.assertEqual(self.post(self.url,self.reader)["code"], self.ticket["code"])
        self.approve()
        with patch("coupons.utc_now", return_value=utc_now()+timedelta(minutes=15)):
            self.post(self.verify,self.shop,410,self.code)
            self.post(self.use,self.shop,410)
            self.assertNotEqual(self.post(self.url,self.reader)["code"], self.ticket["code"])

    def test_permissions(self):
        other = self.register("shop2@example.com",role="business")
        self.create_business(other)
        self.post(self.url,None,401)
        for who,status in [(other,403),(self.reader,403)]:
            self.post(self.verify,who,status,self.code)
            self.post(self.use,who,status)
        self.post(self.verify,self.shop,200,self.code)
        self.post(self.use,self.shop,409)

    def test_limits_and_privacy(self):
        self.approve()
        self.post(self.use,self.shop)
        self.post(self.use,self.shop,409)
        self.post(self.url,self.reader,409)
        self.assertEqual(len(self.get("/api/me/redemptions",self.reader)),1)
        self.assertEqual(len(self.get("/api/me/export",self.reader)["campaignRedemptions"]),1)
        self.call("DELETE","/api/me",{"password":PASSWORD},client=self.reader,expect=204)
        with connect() as db:
            self.assertEqual(tuple(db.execute("SELECT user_id,code FROM campaign_redemptions").fetchone()),(None,None))
            db.execute("UPDATE campaigns SET total_limit=1")
        self.assertEqual(self.get("/api/my/redemptions/stats",self.shop)[0]["used"],1)
        self.assertTrue(next(c for c in self.get("/api/campaigns") if c["id"]==self.cid)["soldOut"])
        self.post(self.url,self.shop,409)

    def test_last_slot(self):
        other = self.register("other@example.com")
        ticket = self.post(self.url,other)
        self.post(self.verify,self.shop,200,{"code":ticket["code"]})
        path = "/api/me/coupons/" + str(ticket["id"])
        self.post(path,other,200,self.get(path,other))
        with connect() as db:
            db.execute("UPDATE campaigns SET total_limit=1")
        self.approve()
        self.post(self.use,self.shop)
        self.post("/api/my/redemptions/"+ticket["code"]+"/use",self.shop,409)

    def test_rate(self):
        for _ in range(20):
            self.post(self.verify,self.shop,404,{"code":"bad"})
        self.post(self.verify,self.shop,429,self.code)
