import base64
import binascii
import json
import re
import subprocess
from pathlib import Path
from uuid import uuid4

from flask import current_app
from werkzeug.exceptions import BadGateway, BadRequest, Conflict, NotFound, ServiceUnavailable


KEY_PART = re.compile(r"[A-Za-z0-9._]{1,40}")
CERT_ID = re.compile(r"[A-Za-z0-9._]{1,100}")


class ChainPending(Exception):
    def __init__(self, tx_id, message, cert_id=None):
        super().__init__(message)
        self.tx_id = tx_id
        self.cert_id = cert_id


def parse_response(output):
    decoder = json.JSONDecoder()
    for position, character in enumerate(output):
        if character != "{":
            continue
        try:
            value, _ = decoder.raw_decode(output[position:])
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get("contract_result"), dict):
            return value
    raise BadGateway("无法识别 CMC 响应。")


def decode_result(response):
    value = response["contract_result"].get("result", "")
    if not isinstance(value, str):
        raise BadGateway("合约返回类型不符合 cc71 协议。")
    try:
        return base64.b64decode(value, validate=True).decode("utf-8")
    except (ValueError, binascii.Error, UnicodeError) as error:
        raise BadGateway("合约结果 Base64 解码失败。") from error


def validate_identity(student_id, name):
    if not KEY_PART.fullmatch(student_id) or not KEY_PART.fullmatch(name):
        raise BadRequest("学生 ID 和姓名须为 1 至 40 位英文字母、数字、点或下划线；姓名请使用拼音。")


class ChainMaker:
    def call(self, method, params, write=False):
        settings = current_app.config
        executable = Path(settings["CMC_PATH"])
        directory = Path(settings["CMC_WORKDIR"])
        sdk_config = Path(settings["SDK_CONFIG_PATH"])
        if not executable.is_file() or not directory.is_dir() or not sdk_config.is_file():
            raise ServiceUnavailable("CMC 路径或 SDK 配置不可用，请检查后端配置。")
        tx_id = uuid4().hex if write else None
        command = [str(executable), "client", "contract", "user", "invoke" if write else "get",
                   "--contract-name=" + settings["CONTRACT_NAME"], "--method=" + method,
                   "--sdk-conf-path=" + str(sdk_config), "--chain-id=" + settings["CHAIN_ID"],
                   "--params=" + json.dumps(params, ensure_ascii=False), "--timeout=60"]
        if write:
            command.extend(["--sync-result=true", "--tx-id=" + tx_id])
        try:
            result = subprocess.run(command, cwd=directory, capture_output=True,
                                    text=True, encoding="utf-8", errors="replace", timeout=75)
        except subprocess.TimeoutExpired as error:
            if write:
                raise ChainPending(tx_id, "交易结果待确认，请勿重复提交；请保留交易编号进行核查。") from error
            raise ServiceUnavailable("链查询超时，请稍后重试。") from error
        except OSError as error:
            current_app.logger.error("CMC process start failed: %s", type(error).__name__)
            raise ServiceUnavailable("无法启动 CMC，请检查文件权限。") from error
        try:
            response = parse_response(result.stdout)
        except BadGateway as error:
            current_app.logger.error("CMC response invalid, method=%s returncode=%s tx_id=%s",
                                     method, result.returncode, tx_id)
            if write:
                raise ChainPending(tx_id, "未获得可靠交易回执，请勿重复提交；请保留交易编号进行核查。") from error
            raise ServiceUnavailable("链服务未返回有效结果，请检查链运行状态。") from error
        contract = response["contract_result"]
        success = result.returncode == 0 and response.get("code", 0) == 0 and contract.get("code", 0) == 0
        if not success:
            if contract.get("code", 0) != 0:
                detail = decode_result(response)
                if "未找到对应证书" in detail:
                    raise NotFound("未找到对应的链上证书。")
                if "证书已撤销" in detail or "证书编号已存在" in detail:
                    raise Conflict(detail)
                if any(word in detail for word in ("参数", "姓名", "查询条件", "学生 ID", "证书编号不合法")):
                    raise BadRequest(detail)
                raise BadGateway("合约执行失败，请联系管理员查看链日志。")
            if write:
                raise ChainPending(tx_id, "交易回执异常，状态待核查，请勿重复提交。")
            raise BadGateway("链查询执行失败。")
        try:
            decoded = decode_result(response)
        except BadGateway as error:
            if write:
                raise ChainPending(tx_id, "交易返回成功，但结果无法解析；请勿重复提交。") from error
            raise
        return decoded, response.get("tx_id") or tx_id

    def query(self, cert_id="", student_id="", name=""):
        if cert_id:
            if not CERT_ID.fullmatch(cert_id):
                raise BadRequest("证书编号格式不正确。")
            params = {"cert_id": cert_id}
        else:
            validate_identity(student_id, name)
            params = {"student_id": student_id, "name": name}
        raw, _ = self.call("queryCertificate", params)
        try:
            certificate = json.loads(raw)
        except ValueError as error:
            raise BadGateway("证书内容不是有效 JSON。") from error
        if not isinstance(certificate, dict) or not isinstance(certificate.get("cert_id"), str):
            raise BadGateway("证书结构不符合协议。")
        return [certificate]

    def list_all(self):
        raw, _ = self.call("listAllCertificates", {})
        try:
            rows = json.loads(raw)
        except ValueError as error:
            raise BadGateway("台账内容不是有效 JSON。") from error
        if not isinstance(rows, list) or any(not isinstance(row, dict) or not isinstance(row.get("cert_id"), str) for row in rows):
            raise BadGateway("台账结构不符合协议。")
        return rows

    def issue(self, fields, operator):
        validate_identity(fields["student_id"], fields["name"])
        message, tx_id = self.call("issueCertificate", fields, write=True)
        prefix = "证书颁发成功，证书ID:"
        if not message.startswith(prefix) or not CERT_ID.fullmatch(message[len(prefix):]):
            raise ChainPending(tx_id, "颁发交易已返回成功，但证书编号无法解析，请勿重复提交。")
        cert_id = message[len(prefix):]
        return self.read_after_write(cert_id, tx_id)

    def revoke(self, cert_id, reason, operator):
        if not CERT_ID.fullmatch(cert_id):
            raise BadRequest("证书编号格式不正确。")
        message, tx_id = self.call("revokeCertificate", {
            "cert_id": cert_id, "revoke_reason": reason, "operator_id": operator,
        }, write=True)
        if message != "证书撤销成功，证书ID:" + cert_id:
            raise ChainPending(tx_id, "撤销交易已返回成功，但回执内容异常，请勿重复提交。", cert_id)
        return self.read_after_write(cert_id, tx_id)

    def read_after_write(self, cert_id, tx_id):
        try:
            return self.query(cert_id=cert_id)[0]
        except (BadGateway, ServiceUnavailable, NotFound) as error:
            raise ChainPending(tx_id, "交易已返回成功，证书详情暂未读取成功；请按编号查询，请勿重复提交。", cert_id) from error
