import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from werkzeug.exceptions import Conflict, NotFound

from .db import get_db


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def calculate_hash(certificate):
    content = dict(certificate, hash="")
    encoded = json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class MockChain:
    def issue(self, fields, operator):
        transaction_id = "mock-tx-" + uuid4().hex
        certificate = dict(fields)
        certificate.update(
            cert_id="mock-cert-" + uuid4().hex,
            hash="", status="valid", tx_id=transaction_id,
            issuer_org=operator, revoke_reason="", revoke_tx_id="",
        )
        certificate["hash"] = calculate_hash(certificate)
        database = get_db()
        created_at = timestamp()
        with database:
            database.execute(
                "INSERT INTO mock_certificates VALUES (?, ?, ?, ?, ?)",
                (certificate["cert_id"], fields["student_id"], fields["name"],
                 json.dumps(certificate, ensure_ascii=False), created_at),
            )
            database.execute(
                "INSERT INTO mock_events (cert_id, operation, operator, tx_id, occurred_at) "
                "VALUES (?, 'ISSUE', ?, ?, ?)",
                (certificate["cert_id"], operator, transaction_id, created_at),
            )
        return certificate

    def query(self, cert_id="", student_id="", name=""):
        database = get_db()
        if cert_id:
            rows = database.execute(
                "SELECT payload FROM mock_certificates WHERE cert_id = ?", (cert_id,)
            ).fetchall()
        else:
            rows = database.execute(
                "SELECT payload FROM mock_certificates WHERE student_id = ? AND name = ? "
                "ORDER BY created_at DESC, cert_id", (student_id, name)
            ).fetchall()
        if not rows:
            raise NotFound("未找到对应的模拟证书。")
        return [json.loads(row["payload"]) for row in rows]

    def list_all(self):
        rows = get_db().execute(
            "SELECT payload FROM mock_certificates ORDER BY created_at DESC, cert_id"
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def revoke(self, cert_id, reason, operator):
        database = get_db()
        with database:
            database.execute("BEGIN IMMEDIATE")
            certificate = self.query(cert_id=cert_id)[0]
            if certificate["status"] == "revoked":
                raise Conflict("证书已经撤销，不能重复撤销。")
            certificate.update(status="revoked", revoke_reason=reason,
                               revoke_tx_id="mock-tx-" + uuid4().hex)
            certificate["hash"] = calculate_hash(certificate)
            database.execute(
                "UPDATE mock_certificates SET payload = ? WHERE cert_id = ?",
                (json.dumps(certificate, ensure_ascii=False), cert_id),
            )
            database.execute(
                "INSERT INTO mock_events (cert_id, operation, operator, tx_id, occurred_at) "
                "VALUES (?, 'REVOKE', ?, ?, ?)",
                (cert_id, operator, certificate["revoke_tx_id"], timestamp()),
            )
        return certificate
