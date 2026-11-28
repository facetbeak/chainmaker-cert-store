import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


ROOT = Path(__file__).resolve().parent
CMC_DIR = Path(os.environ.get("CMC_WORKDIR", str(Path.home() / "chainmaker/chainmaker-go/tools/cmc"))).expanduser().resolve()
ARTIFACTS = ROOT / "evidence"
ARTIFACTS.mkdir(exist_ok=True)


def call(label, arguments, expect_success=True):
    command = [str(CMC_DIR / "cmc"), "client", "contract", "user", *arguments,
               "--contract-name=cc71", "--sdk-conf-path=" + str(CMC_DIR / "testdata/sdk_config.yml")]
    result = subprocess.run(command, cwd=CMC_DIR, capture_output=True, text=True, timeout=180)
    (ARTIFACTS / (label + ".stdout.txt")).write_text(result.stdout, encoding="utf-8")
    (ARTIFACTS / (label + ".stderr.txt")).write_text(result.stderr, encoding="utf-8")
    decoder = json.JSONDecoder()
    response = None
    for position, character in enumerate(result.stdout):
        if character == "{":
            try:
                candidate, _ = decoder.raw_decode(result.stdout[position:])
            except ValueError:
                continue
            if isinstance(candidate, dict) and "contract_result" in candidate:
                response = candidate
                break
    if response is None:
        raise RuntimeError(f"{label}: 无法解析 CMC 结果，查看 evidence 原始输出")
    contract = response.get("contract_result") or {}
    success = result.returncode == 0 and response.get("code", 0) == 0 and contract.get("code", 0) == 0
    if success != expect_success:
        raise RuntimeError(f"{label}: 非预期执行状态 {response}")
    print(label, json.dumps(response, ensure_ascii=False), flush=True)
    return response


def run_method(label, method, params, write=False, expect_success=True):
    arguments = ["invoke" if write else "get", "--method=" + method,
                 "--params=" + json.dumps(params, ensure_ascii=False)]
    if write:
        arguments.append("--sync-result=true")
    return call(label, arguments, expect_success)


def payload(response):
    return base64.b64decode(response["contract_result"]["result"], validate=True).decode("utf-8")


def check_hash(certificate):
    content = dict(certificate, hash="")
    serialized = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    serialized = serialized.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    serialized = serialized.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    if digest != certificate["hash"]:
        raise RuntimeError("当前版本证书 SHA-256 校验失败")


def deploy():
    source = ROOT / "build/cc71.7z"
    target = CMC_DIR / "testdata/claim-docker-go-demo/cc71.7z"
    if target.exists():
        raise RuntimeError("目标 cc71.7z 已存在，停止覆盖，请先检查")
    keys, certificates = [], []
    for organization in range(1, 5):
        admin = CMC_DIR / f"testdata/crypto-config/wx-org{organization}.chainmaker.org/user/admin1"
        key, certificate = admin / "admin1.sign.key", admin / "admin1.sign.crt"
        if not key.is_file() or not certificate.is_file():
            raise RuntimeError("缺少部署签名文件: " + str(admin))
        keys.append(str(key))
        certificates.append(str(certificate))
    shutil.copy2(source, target)
    call("deploy", ["create", "--runtime-type=DOCKER_GO", "--byte-code-path=" + str(target),
                    "--version=1.0", "--params={}", "--sync-result=true",
                    "--admin-key-file-paths=" + ",".join(keys),
                    "--admin-crt-file-paths=" + ",".join(certificates)])


def verify():
    test_id = "TEST_" + datetime.now(timezone.utc).strftime("%Y%m%d") + "_" + uuid4().hex[:8]
    fields = dict(student_id=test_id, name="TestStudent", eduction="本科", school_name="测试高校",
                  major="软件工程", issue_date="20261128", graduation_date="20260630")
    issued = run_method("issue", "issueCertificate", fields, write=True)
    certificate_id = payload(issued).split("证书ID:", 1)[1]
    certificate = json.loads(payload(run_method("query_by_id", "queryCertificate", {"cert_id": certificate_id})))
    by_student = json.loads(payload(run_method("query_by_student", "queryCertificate", {
        "student_id": test_id, "name": "TestStudent"})))
    if certificate != by_student or certificate["status"] != "valid":
        raise RuntimeError("双索引查询不一致")
    check_hash(certificate)
    ledger = json.loads(payload(run_method("list_before", "listAllCertificates", {})))
    if sum(item["cert_id"] == certificate_id for item in ledger) != 1:
        raise RuntimeError("台账缺失或重复")
    params = {"cert_id": certificate_id, "revoke_reason": "TEST: 合约部署验证", "operator_id": "TEST_OPERATOR"}
    run_method("revoke", "revokeCertificate", params, write=True)
    revoked = json.loads(payload(run_method("query_revoked", "queryCertificate", {"cert_id": certificate_id})))
    if revoked["status"] != "revoked" or revoked["hash"] == certificate["hash"]:
        raise RuntimeError("撤销状态或哈希更新失败")
    check_hash(revoked)
    latest = json.loads(payload(run_method("query_student_revoked", "queryCertificate", {
        "student_id": test_id, "name": "TestStudent"})))
    if latest != revoked:
        raise RuntimeError("撤销后双索引不一致")
    run_method("revoke_again", "revokeCertificate", params, write=True, expect_success=False)
    final_ledger = json.loads(payload(run_method("list_after", "listAllCertificates", {})))
    if [item for item in final_ledger if item["cert_id"] == certificate_id] != [revoked]:
        raise RuntimeError("撤销后台账不一致")
    summary = {"contract": "cc71", "student_id": test_id, "cert_id": certificate_id,
               "issue_tx_id": certificate["tx_id"], "revoke_tx_id": revoked["revoke_tx_id"],
               "issue_hash": certificate["hash"], "revoke_hash": revoked["hash"],
               "verified_at": datetime.now(timezone.utc).isoformat(), "status": "passed"}
    (ARTIFACTS / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if sys.argv[1:] == ["deploy"]:
        deploy()
    elif sys.argv[1:] == ["verify"]:
        verify()
    else:
        raise SystemExit("Usage: python3 manage.py deploy|verify")
