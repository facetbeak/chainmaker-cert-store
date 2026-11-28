import hashlib
import hmac
import json
import re

from werkzeug.exceptions import BadGateway, BadRequest


HASH_FIELDS = (
    "student_id", "name", "eduction", "school_name", "major", "issue_date",
    "graduation_date", "cert_id", "hash", "status", "tx_id", "issuer_org",
    "revoke_reason", "revoke_tx_id",
)
EXPERIMENT_FIELDS = ("name", "eduction", "school_name", "major")


def serialize_certificate(certificate):
    if set(certificate) != set(HASH_FIELDS) or any(
        not isinstance(certificate.get(field), str) for field in HASH_FIELDS
    ):
        raise BadGateway("证书字段与 cc71 哈希协议不一致，无法校验。")
    ordered = {field: "" if field == "hash" else certificate[field] for field in HASH_FIELDS}
    serialized = json.dumps(ordered, ensure_ascii=False, separators=(",", ":"))
    serialized = serialized.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    serialized = serialized.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    try:
        serialized.encode("utf-8")
    except UnicodeEncodeError as error:
        raise BadGateway("证书包含无效 Unicode 字符，无法校验。") from error
    return serialized


def compare_hash(certificate):
    serialized = serialize_certificate(certificate)
    encoded = serialized.encode("utf-8")
    computed_hash = hashlib.sha256(encoded).hexdigest()
    stored_hash = certificate["hash"]
    stored_hash_valid = re.fullmatch(r"[0-9a-f]{64}", stored_hash) is not None
    return {
        "stored_hash": stored_hash,
        "computed_hash": computed_hash,
        "stored_hash_valid": stored_hash_valid,
        "matches": stored_hash_valid and hmac.compare_digest(stored_hash, computed_hash),
        "serialized": serialized,
        "byte_length": len(encoded),
    }


def validate_changes(payload):
    if set(payload) != {"changes"} or not isinstance(payload["changes"], dict):
        raise BadRequest("请提供 changes 字段及待对比的内容。")
    changes = payload["changes"]
    if not changes or any(field not in EXPERIMENT_FIELDS for field in changes):
        raise BadRequest("副本对比仅支持姓名、学历、院校和专业。")
    for value in changes.values():
        if not isinstance(value, str) or not 1 <= len(value) <= 200:
            raise BadRequest("副本字段必须为 1 至 200 个字符。")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as error:
            raise BadRequest("副本字段包含无效 Unicode 字符。") from error
    return changes


def build_integrity_report(certificate, changes=None):
    original = compare_hash(certificate)
    experiment = None
    changed_fields = []
    if changes is not None:
        candidate = dict(certificate, **changes)
        experiment = compare_hash(candidate)
        changed_fields = [field for field in EXPERIMENT_FIELDS
                          if field in changes and changes[field] != certificate[field]]
    return {"certificate": certificate, "algorithm": "SHA-256", "original": original,
            "experiment": experiment, "changed_fields": changed_fields}
