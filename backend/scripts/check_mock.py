import getpass
import http.cookiejar
import sys
import urllib.error
import urllib.request
from datetime import date
from uuid import uuid4

from check_auth import check, send as auth_send


def send(*args, **kwargs):
    return auth_send(*args, **kwargs, timeout=170)


def login(username):
    client = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
    )
    session = send(client, "GET", "/api/auth/session", 200)
    result = send(client, "POST", "/api/auth/login", 200, {
        "username": username,
        "password": getpass.getpass(f"请输入 {username} 的密码："),
    }, session["csrf_token"])
    return client, result["csrf_token"]


def main(expected_mode="mock"):
    school, school_token = login("uni_org_bupt")
    info = send(school, "GET", "/api/system", 200)
    check(info.get("mode") == expected_mode, "后端模式与验证脚本不匹配")
    if expected_mode == "chainmaker":
        check(info.get("contract") == "cc71", "真实链合约必须为 cc71")
    today = date.today().strftime("%Y%m%d")
    fields = {
        "student_id": "TEST_" + uuid4().hex[:12], "name": "TestStudent",
        "eduction": "本科", "school_name": "测试高校", "major": "软件工程",
        "issue_date": today, "graduation_date": today,
    }
    send(school, "POST", "/api/certificates", 403, fields)
    invalid = dict(fields, issue_date="20260230")
    send(school, "POST", "/api/certificates", 400, invalid, school_token)
    issued = send(school, "POST", "/api/certificates", 201, fields, school_token)["data"]
    cert_id = issued["cert_id"]
    check(cert_id.startswith("mock-cert-" if expected_mode == "mock" else "cert_TEST_"), "证书编号与模式不匹配")
    send(school, "GET", "/api/certificates", 403)
    send(school, "POST", f"/api/certificates/{cert_id}/revoke", 403,
         {"revoke_reason": "不应被允许"}, school_token)
    print("PASS 高校：颁发、日期校验及越权拦截")

    reader, reader_token = login("query_org")
    result = send(reader, "GET", f"/api/certificates/query?cert_id={cert_id}", 200)
    check(result["data"][0] == issued, "查询内容与颁发结果不一致")
    send(reader, "POST", "/api/certificates", 403, fields, reader_token)
    send(reader, "GET", "/api/certificates", 403)
    send(reader, "POST", f"/api/certificates/{cert_id}/revoke", 403,
         {"revoke_reason": "不应被允许"}, reader_token)
    print("PASS 查询机构：查询及颁发、撤销、台账越权拦截")

    regulator, regulator_token = login("edu_org_moe")
    identity = send(regulator, "GET", "/api/auth/session", 200)
    check("certificate:issue" in identity["user"]["permissions"], "教育主管部门缺少颁发权限声明")
    ledger = send(regulator, "GET", "/api/certificates", 200)["data"]
    check(any(item["cert_id"] == cert_id for item in ledger), "台账缺少刚颁发的证书")
    revoked = send(regulator, "POST", f"/api/certificates/{cert_id}/revoke", 200,
                   {"revoke_reason": "TEST：接口撤销验证"}, regulator_token)["data"]
    check(revoked["status"] == "revoked", "撤销状态错误")
    check(revoked["hash"] != issued["hash"], "撤销后内容哈希未更新")
    send(regulator, "POST", f"/api/certificates/{cert_id}/revoke", 409,
         {"revoke_reason": "TEST：重复撤销"}, regulator_token)
    queried = send(reader, "GET", f"/api/certificates/query?cert_id={cert_id}", 200)
    check(queried["data"][0] == revoked, "查询未反映撤销结果")
    print("PASS 教育主管部门：颁发权限声明、台账、撤销与重复撤销；未执行该角色的实际颁发")
    for client, token in ((school, school_token), (reader, reader_token), (regulator, regulator_token)):
        send(client, "POST", "/api/auth/logout", 200, {}, token)
    print(f"{expected_mode} 业务接口验证通过；保留测试记录：{cert_id}")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, KeyError, ValueError, urllib.error.URLError) as error:
        print(f"FAIL：{error}", file=sys.stderr)
        sys.exit(1)
