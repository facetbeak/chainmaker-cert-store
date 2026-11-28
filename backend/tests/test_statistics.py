import unittest
from datetime import date
from unittest.mock import patch

from flask import Flask
from werkzeug.exceptions import BadGateway

from app.certificates import blueprint
from app.statistics import aggregate_certificates


def certificate(cert_id, **changes):
    return {"cert_id": cert_id, "status": "valid", "issue_date": "20261128",
            "eduction": "本科", "school_name": "测试高校", **changes}


class StatisticsTests(unittest.TestCase):
    def test_empty_ledger_has_twelve_months_across_year_boundary(self):
        data = aggregate_certificates([], date(2026, 11, 28))
        self.assertEqual(data["summary"]["total"], 0)
        self.assertEqual(len(data["monthly_issues"]), 12)
        self.assertEqual(data["monthly_issues"][0], {"month": "2025-12", "count": 0})
        self.assertEqual(data["monthly_issues"][-1], {"month": "2026-11", "count": 0})
        self.assertEqual(data["education"], [])
        self.assertEqual(data["schools"], [])

    def test_duplicate_indexes_and_revoked_records(self):
        first = certificate("cert_TEST_1")
        second = certificate("cert_TEST_2", status="revoked", issue_date="20251201", eduction="硕士")
        old = certificate("cert_TEST_3", issue_date="20251130", school_name="另一高校")
        data = aggregate_certificates([first, dict(first), second, old], date(2026, 11, 28))
        self.assertEqual(data["summary"]["total"], 3)
        self.assertEqual(data["summary"]["valid"], 2)
        self.assertEqual(data["summary"]["revoked"], 1)
        self.assertEqual(data["summary"]["schools"], 2)
        self.assertEqual(sum(row["count"] for row in data["monthly_issues"]), 2)
        self.assertEqual(data["monthly_issues"][0]["count"], 1)
        for group in ("education", "schools"):
            self.assertEqual(sum(row["count"] for row in data[group]), 3)

    def test_unknown_status_invalid_date_and_missing_school_are_visible(self):
        rows = [certificate("cert_TEST_1", status="other", issue_date="20260230", school_name=""),
                certificate("cert_TEST_2", issue_date="2026021", eduction=None),
                certificate("cert_TEST_3", issue_date="20240229")]
        data = aggregate_certificates(rows, date(2026, 11, 28))
        self.assertEqual(data["summary"]["unknown_status"], 1)
        self.assertEqual(data["summary"]["invalid_issue_dates"], 2)
        self.assertEqual(data["summary"]["schools"], 1)
        self.assertIn({"name": "未填写", "count": 1}, data["schools"])
        self.assertEqual(sum(row["count"] for row in data["monthly_issues"]), 0)

    def test_conflicting_duplicate_is_not_silently_counted(self):
        with self.assertRaises(BadGateway):
            aggregate_certificates([certificate("same"), certificate("same", status="revoked")], date(2026, 11, 28))

    def test_route_denies_other_roles_before_reading_chain(self):
        app = Flask(__name__)
        app.config.update(SECRET_KEY="test-only", CHAIN_MODE="chainmaker", CONTRACT_NAME="cc71", CHAIN_ID="chain1")
        app.register_blueprint(blueprint)
        for identity, status in ((None, 401), ({"role": "uni"}, 403), ({"role": "query"}, 403)):
            with self.subTest(identity=identity):
                with patch("app.auth.current_user", return_value=identity), patch("app.certificates.adapter") as adapter:
                    response = app.test_client().get("/api/certificates/statistics")
                    self.assertEqual(response.status_code, status)
                    adapter.assert_not_called()

    def test_route_returns_aggregates_from_one_read_and_propagates_failure(self):
        app = Flask(__name__)
        app.config.update(SECRET_KEY="test-only", CHAIN_MODE="chainmaker", CONTRACT_NAME="cc71", CHAIN_ID="chain1")
        app.register_blueprint(blueprint)
        with patch("app.auth.current_user", return_value={"role": "edu"}), patch("app.certificates.adapter") as adapter:
            adapter.return_value.list_all.return_value = [certificate("cert_TEST_1", name="PrivateName")]
            response = app.test_client().get("/api/certificates/statistics")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["data"]["summary"]["total"], 1)
            self.assertEqual(response.json["contract"], "cc71")
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertNotIn("PrivateName", response.get_data(as_text=True))
            adapter.return_value.list_all.assert_called_once_with()
            adapter.return_value.list_all.side_effect = BadGateway("链查询失败")
            failed = app.test_client().get("/api/certificates/statistics")
            self.assertEqual(failed.status_code, 502)
            self.assertNotIn("data", failed.json)


if __name__ == "__main__":
    unittest.main()
