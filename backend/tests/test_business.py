import unittest
from contextlib import contextmanager
from unittest.mock import patch

from flask import Flask
from werkzeug.exceptions import Conflict, NotFound, ServiceUnavailable

from app.auth import blueprint as auth_blueprint
from app.certificates import blueprint
from app.chainmaker import ChainPending


@contextmanager
def simulated_user(identity):
    with patch("app.auth.current_user", return_value=identity), patch("app.certificates.current_user", return_value=identity):
        yield


class BusinessRouteTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="test-only", CHAIN_MODE="chainmaker", CONTRACT_NAME="cc71", CHAIN_ID="chain1")
        app.register_blueprint(blueprint)
        app.register_blueprint(auth_blueprint)
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["csrf_token"] = "test-csrf"
        self.headers = {"X-CSRF-Token": "test-csrf"}
        self.fields = {
            "student_id": "TEST_REVIEW", "name": "TestStudent", "eduction": "本科",
            "school_name": "测试高校", "major": "软件工程",
            "issue_date": "20261128", "graduation_date": "20260630",
        }

    def test_anonymous_business_routes_are_denied_before_chain_access(self):
        requests = [
            ("GET", "/api/certificates/query?cert_id=cert_TEST", None),
            ("GET", "/api/certificates", None),
            ("POST", "/api/certificates", self.fields),
            ("POST", "/api/certificates/cert_TEST/revoke", {"revoke_reason": "TEST"}),
        ]
        with simulated_user(None), patch("app.certificates.adapter") as adapter:
            for method, path, payload in requests:
                with self.subTest(path=path, method=method):
                    response = self.client.open(path, method=method, json=payload, headers=self.headers)
                    self.assertEqual(response.status_code, 401)
            adapter.assert_not_called()

    def test_role_permissions_block_disallowed_business_operations(self):
        requests = [
            ("query", "POST", "/api/certificates", self.fields),
            ("query", "GET", "/api/certificates", None),
            ("uni", "GET", "/api/certificates", None),
            ("query", "POST", "/api/certificates/cert_TEST/revoke", {"revoke_reason": "TEST"}),
            ("uni", "POST", "/api/certificates/cert_TEST/revoke", {"revoke_reason": "TEST"}),
        ]
        for role, method, path, payload in requests:
            with self.subTest(role=role, path=path), simulated_user({"role": role}), patch("app.certificates.adapter") as adapter:
                response = self.client.open(path, method=method, json=payload, headers=self.headers)
                self.assertEqual(response.status_code, 403)
                adapter.assert_not_called()

    def test_query_modes_and_invalid_combinations(self):
        with simulated_user({"role": "query"}), patch("app.certificates.adapter") as adapter:
            adapter.return_value.query.return_value = [{"cert_id": "cert_TEST"}]
            self.assertEqual(self.client.get("/api/certificates/query?cert_id=cert_TEST").status_code, 200)
            adapter.return_value.query.assert_called_with("cert_TEST", "", "")
            self.assertEqual(self.client.get("/api/certificates/query?student_id=TEST_REVIEW&name=TestStudent").status_code, 200)
            adapter.return_value.query.assert_called_with("", "TEST_REVIEW", "TestStudent")
            adapter.reset_mock()
            for query in ({}, {"student_id": "TEST_REVIEW"}, {"name": "TestStudent"},
                          {"cert_id": "cert_TEST", "name": "TestStudent"}, {"cert_id": "a" * 201}):
                with self.subTest(query=query):
                    self.assertEqual(self.client.get("/api/certificates/query", query_string=query).status_code, 400)
            adapter.assert_not_called()

    def test_issue_fields_and_dates_rejected_before_chain_access(self):
        invalid = [[], dict(self.fields, major="   "), dict(self.fields, name=12),
                   dict(self.fields, issue_date="20260230"), dict(self.fields, issue_date="2026-11-28"),
                   dict(self.fields, graduation_date="20261129"), dict(self.fields, major="\ud800")]
        with simulated_user({"role": "uni", "username": "school"}), patch("app.certificates.adapter") as adapter:
            for payload in invalid:
                with self.subTest(payload=payload):
                    response = self.client.post("/api/certificates", json=payload, headers=self.headers)
                    self.assertEqual(response.status_code, 400)
            adapter.assert_not_called()

    def test_write_csrf_and_empty_revoke_reason_are_rejected(self):
        with simulated_user({"role": "edu", "username": "regulator"}), patch("app.certificates.adapter") as adapter:
            self.assertEqual(self.client.post("/api/certificates/cert_TEST/revoke", json={"revoke_reason": "TEST"}).status_code, 403)
            response = self.client.post("/api/certificates/cert_TEST/revoke", json={"revoke_reason": "  "}, headers=self.headers)
            self.assertEqual(response.status_code, 400)
            self.assertIn("撤销原因", response.json["error"]["message"])
            adapter.assert_not_called()

    def test_allowed_writes_use_authenticated_operator(self):
        for role, username in (("uni", "uni_org_bupt"), ("edu", "edu_org_moe")):
            with self.subTest(role=role), simulated_user({"role": role, "username": username}), patch("app.certificates.adapter") as adapter:
                adapter.return_value.issue.return_value = {"cert_id": "cert_TEST"}
                response = self.client.post("/api/certificates", json=dict(self.fields, operator_id="another-user"), headers=self.headers)
                self.assertEqual(response.status_code, 201)
                adapter.return_value.issue.assert_called_once_with(self.fields, username)
        with simulated_user({"role": "edu", "username": "regulator"}), patch("app.certificates.adapter") as adapter:
            adapter.return_value.revoke.return_value = {"cert_id": "cert_TEST", "status": "revoked"}
            response = self.client.post("/api/certificates/cert_TEST/revoke", json={"revoke_reason": "TEST", "operator_id": "another-user"}, headers=self.headers)
            self.assertEqual(response.status_code, 200)
            adapter.return_value.revoke.assert_called_once_with("cert_TEST", "TEST", "regulator")

    def test_session_declares_business_permissions_for_each_role(self):
        expected = {
            "query": ["certificate:query"],
            "uni": ["certificate:query", "certificate:issue"],
            "edu": ["certificate:query", "certificate:issue", "certificate:revoke", "certificate:list"],
        }
        for role, permissions in expected.items():
            with self.subTest(role=role), simulated_user({"id": 1, "username": "test-user", "role": role}):
                response = self.client.get("/api/auth/session")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json["user"]["permissions"], permissions)

    def test_not_found_empty_ledger_and_service_failure_stay_distinct(self):
        with simulated_user({"role": "edu"}), patch("app.certificates.adapter") as adapter:
            adapter.return_value.query.side_effect = NotFound("未找到证书")
            self.assertEqual(self.client.get("/api/certificates/query?cert_id=cert_TEST").status_code, 404)
            adapter.return_value.list_all.return_value = []
            response = self.client.get("/api/certificates")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["data"], [])
            adapter.return_value.list_all.side_effect = ServiceUnavailable("链暂不可用")
            response = self.client.get("/api/certificates")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("data", response.json)

    def test_repeated_revoke_and_pending_transaction_are_distinct(self):
        with simulated_user({"role": "edu", "username": "regulator"}), patch("app.certificates.adapter") as adapter:
            adapter.return_value.revoke.side_effect = Conflict("证书已经撤销")
            response = self.client.post("/api/certificates/cert_TEST/revoke", json={"revoke_reason": "TEST"}, headers=self.headers)
            self.assertEqual(response.status_code, 409)
            adapter.return_value.revoke.reset_mock()
            adapter.return_value.revoke.side_effect = ChainPending("pending-test-tx", "结果待确认", "cert_TEST")
            response = self.client.post("/api/certificates/cert_TEST/revoke", json={"revoke_reason": "TEST"}, headers=self.headers)
            self.assertEqual(response.status_code, 504)
            self.assertEqual(response.json["error"]["code"], "CHAIN_PENDING")
            self.assertEqual(response.json["tx_id"], "pending-test-tx")
            adapter.return_value.revoke.assert_called_once()


if __name__ == "__main__":
    unittest.main()
