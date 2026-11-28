import copy
import unittest
from unittest.mock import call, patch

from flask import Flask
from werkzeug.exceptions import BadGateway, BadRequest, ServiceUnavailable

from app.certificates import blueprint
from app.integrity import build_integrity_report, compare_hash, serialize_certificate, validate_changes


def issued_certificate():
    return {
        "student_id": "TEST_20261128_e3584663", "name": "TestStudent", "eduction": "本科",
        "school_name": "测试高校", "major": "软件工程", "issue_date": "20261128",
        "graduation_date": "20260630", "cert_id": "cert_TEST_20261128_e3584663_18ec1ef3",
        "hash": "b2421b7db7379507fccc00c1c4dcee182c250cf6f9fd9070d90f2a9e86127388",
        "status": "valid", "tx_id": "18ec1ef341239150cacf4774ed78c31b773df93164db44fba7e6514f728f9f2a",
        "issuer_org": "wx-org1.chainmaker.org", "revoke_reason": "", "revoke_tx_id": "",
    }


class IntegrityTests(unittest.TestCase):
    def test_real_issued_record_and_unordered_input_match_deployed_contract(self):
        certificate = issued_certificate()
        unordered = dict(reversed(list(certificate.items())))
        self.assertTrue(compare_hash(unordered)["matches"])
        self.assertEqual(compare_hash(unordered)["computed_hash"], certificate["hash"])
        self.assertEqual(unordered["hash"], certificate["hash"])

    def test_real_revoked_record_matches_its_new_hash(self):
        certificate = dict(issued_certificate(), status="revoked", revoke_reason="TEST: 合约部署验证",
                           revoke_tx_id="18ec1ef38694f199ca8985e221cf267c1820cb45c4b44bf8b3efedd6c70ad977",
                           hash="d0fb4f8410ead53b9150afa4c1d71bb78ece66303101cc75fa7bf2a888b5e9d3")
        self.assertTrue(compare_hash(certificate)["matches"])
        self.assertEqual(certificate["status"], "revoked")

    def test_go_string_escaping_and_utf8(self):
        certificate = dict(issued_certificate(), major='研发<&>\u2028\u2029"\\\n\t\x01')
        serialized = serialize_certificate(certificate)
        self.assertIn(r'"major":"研发\u003c\u0026\u003e\u2028\u2029\"\\\n\t\u0001"', serialized)
        self.assertIn('"hash":""', serialized)
        self.assertEqual(compare_hash(certificate)["byte_length"], len(serialized.encode("utf-8")))

    def test_copy_experiment_preserves_original_and_detects_changes(self):
        certificate = issued_certificate()
        before = copy.deepcopy(certificate)
        report = build_integrity_report(certificate, {"major": "软件工程 "})
        self.assertTrue(report["original"]["matches"])
        self.assertFalse(report["experiment"]["matches"])
        self.assertEqual(report["changed_fields"], ["major"])
        self.assertEqual(certificate, before)
        unchanged = build_integrity_report(certificate, {"major": "软件工程"})
        self.assertTrue(unchanged["experiment"]["matches"])
        self.assertEqual(unchanged["changed_fields"], [])

    def test_malformed_hash_and_schema_are_not_accepted_as_matching(self):
        report = compare_hash(dict(issued_certificate(), hash="不合法"))
        self.assertFalse(report["stored_hash_valid"])
        self.assertFalse(report["matches"])
        for field in ("name", "revoke_reason", "hash"):
            certificate = issued_certificate()
            del certificate[field]
            with self.subTest(field=field), self.assertRaises(BadGateway):
                compare_hash(certificate)
        with self.assertRaises(BadGateway):
            compare_hash(dict(issued_certificate(), extra="unexpected"))

    def test_changes_cannot_replace_hash_or_control_fields(self):
        for payload in ({"changes": {"hash": "0" * 64}}, {"changes": {"status": "valid"}},
                        {"changes": {}}, {"changes": {"major": 1}},
                        {"changes": {"major": "\ud800"}}, {"changes": {"major": "a" * 201}}):
            with self.subTest(payload=payload), self.assertRaises(BadRequest):
                validate_changes(payload)


class IntegrityRouteTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.config.update(SECRET_KEY="test-only", CHAIN_MODE="chainmaker", CONTRACT_NAME="cc71", CHAIN_ID="chain1")
        app.register_blueprint(blueprint)
        self.client = app.test_client()
        self.url = "/api/certificates/" + issued_certificate()["cert_id"] + "/integrity"

    def test_anonymous_request_does_not_read_chain(self):
        with patch("app.auth.current_user", return_value=None), patch("app.certificates.adapter") as adapter:
            self.assertEqual(self.client.get(self.url).status_code, 401)
            adapter.assert_not_called()

    def test_all_query_roles_can_verify(self):
        for role in ("query", "uni", "edu"):
            with self.subTest(role=role), patch("app.auth.current_user", return_value={"role": role}), patch("app.certificates.adapter") as adapter:
                adapter.return_value.query.return_value = [issued_certificate()]
                response = self.client.get(self.url)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json["data"]["original"]["matches"])
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual(adapter.return_value.method_calls, [call.query(cert_id=issued_certificate()["cert_id"])])

    def test_experiment_requires_csrf_and_only_reads_chain(self):
        with self.client.session_transaction() as session:
            session["csrf_token"] = "test-csrf"
        with patch("app.auth.current_user", return_value={"role": "query"}), patch("app.certificates.adapter") as adapter:
            payload = {"changes": {"eduction": "硕士"}}
            self.assertEqual(self.client.post(self.url + "/experiment", json=payload).status_code, 403)
            adapter.assert_not_called()
            original = issued_certificate()
            adapter.return_value.query.return_value = [original]
            response = self.client.post(self.url + "/experiment", json=payload, headers={"X-CSRF-Token": "test-csrf"})
            self.assertEqual(response.status_code, 200)
            self.assertFalse(response.json["data"]["experiment"]["matches"])
            self.assertEqual(original, issued_certificate())
            self.assertEqual(adapter.return_value.method_calls, [call.query(cert_id=original["cert_id"])])

    def test_chain_error_is_not_a_successful_verification(self):
        with patch("app.auth.current_user", return_value={"role": "query"}), patch("app.certificates.adapter") as adapter:
            adapter.return_value.query.side_effect = ServiceUnavailable("链暂不可用")
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("data", response.json)


if __name__ == "__main__":
    unittest.main()
