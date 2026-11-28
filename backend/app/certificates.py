from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, jsonify, request
from werkzeug.exceptions import BadGateway, BadRequest, HTTPException

from .auth import current_user, permission_required, protect_auth_requests
from .mock_chain import MockChain
from .chainmaker import ChainMaker, ChainPending
from .statistics import aggregate_certificates
from .integrity import build_integrity_report, validate_changes


blueprint = Blueprint("certificates", __name__, url_prefix="/api")
def adapter():
    return ChainMaker() if current_app.config["CHAIN_MODE"] == "chainmaker" else MockChain()


def chain_mode():
    return current_app.config["CHAIN_MODE"]
FIELDS = ("student_id", "name", "eduction", "school_name", "major", "issue_date", "graduation_date")
FIELD_LABELS = {"student_id": "学生 ID", "name": "姓名", "eduction": "学历", "school_name": "院校",
                "major": "专业", "issue_date": "颁发日期", "graduation_date": "毕业日期", "revoke_reason": "撤销原因"}


@blueprint.before_request
def protect_writes():
    return protect_auth_requests()


@blueprint.after_request
def mark_simulation(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Chain-Mode"] = chain_mode()
    return response


@blueprint.errorhandler(HTTPException)
def business_error(error):
    return jsonify(mode=chain_mode(), error={"code": error.code, "message": error.description}), error.code


@blueprint.errorhandler(ChainPending)
def pending_transaction(error):
    return jsonify(mode=chain_mode(), error={"code": "CHAIN_PENDING", "message": str(error)},
                   tx_id=error.tx_id, cert_id=error.cert_id), 504


def text_field(payload, field, maximum=200):
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise BadRequest(f"{FIELD_LABELS.get(field, field)}必须为 1 至 {maximum} 个字符。")
    value = value.strip()
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise BadRequest("字段包含无效字符。") from error
    return value


def json_body():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise BadRequest("请提交 JSON 对象。")
    return payload


@blueprint.get("/system")
def system_info():
    return jsonify(mode=chain_mode(), contract=current_app.config["CONTRACT_NAME"],
                   chain_id=current_app.config["CHAIN_ID"], connection_status="unchecked",
                   real_chain_connected=False if chain_mode() == "mock" else None)


@blueprint.get("/certificates/query")
@permission_required("certificate:query")
def query():
    cert_id = request.args.get("cert_id", "").strip()
    student_id = request.args.get("student_id", "").strip()
    name = request.args.get("name", "").strip()
    if cert_id and (student_id or name):
        raise BadRequest("证书编号与学生信息只能选择一种查询方式。")
    if not cert_id and not (student_id and name):
        raise BadRequest("请提供证书编号，或完整的学生 ID 与姓名。")
    if any(len(value) > 200 for value in (cert_id, student_id, name)):
        raise BadRequest("查询字段过长。")
    return jsonify(mode=chain_mode(), data=adapter().query(cert_id, student_id, name))


@blueprint.get("/certificates")
@permission_required("certificate:list")
def list_all():
    return jsonify(mode=chain_mode(), data=adapter().list_all())


@blueprint.post("/certificates")
@permission_required("certificate:issue")
def issue():
    payload = json_body()
    fields = {field: text_field(payload, field) for field in FIELDS}
    for field in ("issue_date", "graduation_date"):
        try:
            value = fields[field]
            if len(value) != 8 or not value.isascii() or not value.isdigit():
                raise ValueError()
            datetime.strptime(value, "%Y%m%d")
        except ValueError as error:
            raise BadRequest(f"{FIELD_LABELS[field]}必须为有效的 YYYYMMDD 日期。") from error
    if fields["graduation_date"] > fields["issue_date"]:
        raise BadRequest("毕业日期不能晚于颁发日期。")
    return jsonify(mode=chain_mode(), data=adapter().issue(fields, current_user()["username"])), 201


@blueprint.get("/certificates/statistics")
@permission_required("certificate:list")
def statistics():
    rows = adapter().list_all()
    generated_at = datetime.now(timezone(timedelta(hours=8)))
    data = aggregate_certificates(rows, generated_at.date())
    return jsonify(mode=chain_mode(), contract=current_app.config["CONTRACT_NAME"],
                   chain_id=current_app.config["CHAIN_ID"],
                   generated_at=generated_at.isoformat(timespec="seconds"), data=data)


@blueprint.post("/certificates/<cert_id>/revoke")
@permission_required("certificate:revoke")
def revoke(cert_id):
    reason = text_field(json_body(), "revoke_reason", 500)
    return jsonify(mode=chain_mode(), data=adapter().revoke(cert_id, reason, current_user()["username"]))


def integrity_response(cert_id, changes=None):
    if chain_mode() != "chainmaker":
        raise BadRequest("本校验接口仅适用于 cc71 真实链证书。")
    certificates = adapter().query(cert_id=cert_id)
    if len(certificates) != 1 or certificates[0].get("cert_id") != cert_id:
        raise BadGateway("链上查询结果与待校验证书编号不一致。")
    report = build_integrity_report(certificates[0], changes)
    checked_at = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    return jsonify(mode=chain_mode(), checked_at=checked_at, data=report)


@blueprint.get("/certificates/<cert_id>/integrity")
@permission_required("certificate:query")
def verify_integrity(cert_id):
    return integrity_response(cert_id)


@blueprint.post("/certificates/<cert_id>/integrity/experiment")
@permission_required("certificate:query")
def experiment_integrity(cert_id):
    changes = validate_changes(json_body())
    return integrity_response(cert_id, changes)
