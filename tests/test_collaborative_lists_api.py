import sqlite3

from test_lists_api import ListApiCase


class CollaborativeListsTests(ListApiCase):
    def setup_list(self):
        owner_user, owner = self.signup()
        editor_user, editor = self.signup("editor@example.test")
        path = self.create_list(owner)
        tokens = self.request("GET", path, cookie=owner)[1]
        return owner_user, owner, editor_user, editor, path, tokens

    def enable(self, owner, path, value=True):
        status, body, _ = self.request("PUT", path, {"isCollaborative": value}, cookie=owner)
        self.assertEqual((status, body["isCollaborative"]), (200, value))

    def join(self, token, cookie, status=200):
        response = self.request("POST", f"/api/shared/{token}/join", cookie=cookie)
        self.assertEqual(response[0], status)
        return response[1]

    def test_join_validity_and_public_privacy(self):
        _, owner, _, editor, path, tokens = self.setup_list()
        token = tokens["editToken"]
        self.join("invalid", editor, 404)
        self.join(token, editor, 404)
        self.assertEqual(self.request("GET", "/api/shared/" + token)[0], 404)
        self.enable(owner, path)
        self.join(token, None, 401)
        self.join(token, owner, 409)
        self.join(tokens["viewToken"], editor, 404)
        status, shared, _ = self.request("GET", "/api/shared/" + token)
        self.assertEqual(status, 200)
        self.assertEqual(set(shared), {"name", "ownerName", "items", "joinable"})
        self.assertIs(shared["joinable"], True)
        self.assertNotIn(token, str(shared))
        self.assertNotIn("@example.test", str(shared))
        self.assertEqual(self.request("POST", f"/api/shared/{token}/join", cookie=editor, csrf=False)[0], 403)
        expected = {"listId": tokens["id"]}
        self.assertEqual(self.join(token, editor), expected)
        self.assertEqual(self.join(token, editor), expected)

    def test_role_matrix_and_item_permissions(self):
        _, owner, editor_user, editor, path, tokens = self.setup_list()
        _, stranger = self.signup("stranger@example.test")
        self.enable(owner, path)
        self.join(tokens["editToken"], editor)
        self.add_item(owner, path, 1)
        self.add_item(editor, path, 2)
        self.assertEqual(self.request("GET", "/api/lists", cookie=editor)[1][0]["role"], "editor")
        self.assertEqual(self.request("GET", "/api/lists", cookie=stranger)[1], [])
        status, detail, _ = self.request("GET", path, cookie=editor)
        self.assertEqual((status, detail["role"]), (200, "editor"))
        self.assertNotIn("editToken", detail)
        self.assertNotIn("viewToken", detail)
        self.assertEqual({member["role"] for member in detail["members"]}, {"owner", "editor"})
        self.assertTrue(all(set(member) == {"userId", "displayName", "role"} for member in detail["members"]))
        self.assertEqual([item["canEdit"] for item in detail["items"]], [False, True])
        self.assertEqual(self.request("GET", path + "/suggest", cookie=editor)[0], 200)

        for method, suffix, body in (
            ("GET", "", None), ("GET", "/suggest", None), ("PUT", "", {"name": "Yeni"}),
            ("DELETE", "", None), ("POST", "/items", {"businessId": 3}),
            ("PUT", "/items/1", {"note": "Not"}), ("DELETE", "/items/1", None),
            ("POST", "/share/rotate", None), ("DELETE", "/members/me", None),
            ("DELETE", f"/members/{editor_user['id']}", None),
            ("POST", "/items/1/vote", None), ("DELETE", "/items/1/vote", None),
        ):
            with self.subTest(role="stranger", method=method, suffix=suffix):
                self.assertEqual(self.request(method, path + suffix, body, cookie=stranger)[0], 404)

        for method, suffix, body in (
            ("PUT", "", {"name": "Yeni"}), ("PUT", "", {"visibility": "link"}),
            ("PUT", "", {"isCollaborative": False}), ("DELETE", "", None),
            ("POST", "/share/rotate", None), ("DELETE", f"/members/{editor_user['id']}", None),
            ("PUT", "/items/1", {"note": "Not"}), ("DELETE", "/items/1", None),
            ("PUT", "/items/2", {"position": 0}),
        ):
            with self.subTest(role="editor", method=method, suffix=suffix):
                self.assertEqual(self.request(method, path + suffix, body, cookie=editor)[0], 404)
        self.assertEqual(self.request("PUT", path + "/items/2", {"note": "Not"}, cookie=editor)[0], 200)
        self.assertEqual(self.request("DELETE", path + "/items/2", cookie=editor)[0], 204)
        self.assertEqual(self.request("PUT", path, {"isCollaborative": 1}, cookie=owner)[1]["field"], "isCollaborative")

    def test_disabling_then_reopening_keeps_membership(self):
        _, owner, _, editor, path, tokens = self.setup_list()
        self.enable(owner, path)
        self.join(tokens["editToken"], editor)
        self.enable(owner, path, False)
        self.assertEqual(self.request("GET", path, cookie=editor)[0], 404)
        self.assertEqual(self.request("GET", "/api/lists", cookie=editor)[1], [])
        self.assertEqual(self.request("GET", "/api/shared/" + tokens["editToken"])[0], 404)
        self.join(tokens["editToken"], editor, 404)
        self.enable(owner, path)
        self.assertEqual(self.request("GET", path, cookie=editor)[0], 200)

    def test_remove_leave_and_rotate(self):
        _, owner, editor_user, editor, path, tokens = self.setup_list()
        self.enable(owner, path)
        self.join(tokens["editToken"], editor)
        self.assertEqual(self.request("DELETE", path + "/members/me", cookie=owner)[0], 409)
        self.assertEqual(self.request("DELETE", path + "/members/me", cookie=editor)[0], 204)
        self.assertEqual(self.request("GET", path, cookie=editor)[0], 404)
        self.join(tokens["editToken"], editor)
        self.assertEqual(self.request("DELETE", f"{path}/members/{editor_user['id']}", cookie=owner)[0], 204)
        self.assertEqual(self.request("GET", path, cookie=editor)[0], 404)
        rotated = self.request("POST", path + "/share/rotate", cookie=owner)[1]
        self.assertEqual(self.request("GET", "/api/shared/" + tokens["editToken"])[0], 404)
        self.join(tokens["editToken"], editor, 404)
        self.join(rotated["editToken"], editor)

    def test_vote_order_personal_state_and_cascade(self):
        _, owner, _, editor, path, tokens = self.setup_list()
        self.enable(owner, path)
        self.join(tokens["editToken"], editor)
        self.add_item(owner, path, 1)
        self.add_item(editor, path, 2)
        vote = path + "/items/2/vote"
        self.assertEqual(self.request("POST", vote, cookie=editor, csrf=False)[0], 403)
        self.assertEqual(self.request("POST", vote, cookie=editor)[0], 201)
        self.assertEqual(self.request("POST", vote, cookie=editor)[0], 409)
        own_view = self.request("GET", path, cookie=editor)[1]["items"]
        owner_view = self.request("GET", path, cookie=owner)[1]["items"]
        self.assertEqual([item["businessId"] for item in own_view], [2, 1])
        self.assertEqual((own_view[0]["votes"], own_view[0]["votedByMe"], own_view[0]["addedByName"]), (1, True, "Ada"))
        self.assertFalse(owner_view[0]["votedByMe"])
        self.assertEqual(self.request("POST", vote, cookie=owner)[0], 201)
        self.assertEqual(self.request("DELETE", vote, cookie=editor)[0], 204)
        self.assertEqual(self.request("DELETE", vote, cookie=editor)[0], 204)
        self.assertEqual(self.request("DELETE", vote, cookie=owner)[0], 204)
        self.assertEqual([item["businessId"] for item in self.request("GET", path, cookie=owner)[1]["items"]], [1, 2])
        self.assertEqual(self.request("POST", vote, cookie=owner)[0], 201)
        self.assertEqual(self.request("DELETE", path + "/items/2", cookie=owner)[0], 204)
        with sqlite3.connect(self.db_path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM list_votes").fetchone()[0], 0)

    def test_leaving_and_removal_delete_only_members_own_votes_in_that_list(self):
        _, owner, editor_user, editor, path, tokens = self.setup_list()
        other = self.create_list(owner, "İkinci liste")
        for target in (path, other):
            self.enable(owner, target)
            token = self.request("GET", target, cookie=owner)[1]["editToken"]
            self.join(token, editor)
            self.add_item(editor, target, 1)
            for cookie in (owner, editor):
                self.assertEqual(self.request("POST", target + "/items/1/vote", cookie=cookie)[0], 201)
        self.assertEqual(self.request("DELETE", path + "/members/me", cookie=editor)[0], 204)
        self.assertEqual(self.request("GET", path, cookie=owner)[1]["items"][0]["votes"], 1)
        self.assertEqual(self.request("GET", other, cookie=owner)[1]["items"][0]["votes"], 2)
        self.join(tokens["editToken"], editor)
        self.assertEqual(self.request("POST", path + "/items/1/vote", cookie=editor)[0], 201)
        self.assertEqual(self.request("DELETE", f"{path}/members/{editor_user['id']}", cookie=owner)[0], 204)
        self.assertEqual(self.request("GET", path, cookie=owner)[1]["items"][0]["votes"], 1)
        self.assertEqual(self.request("GET", other, cookie=owner)[1]["items"][0]["votes"], 2)
