import getpass
import http.cookiejar
import json
import sys
import urllib.error
import urllib.request


BASE_URL = "http://127.0.0.1:5000"
ACCOUNTS = (
    ("query_org", "query", ["certificate:query"]),
    ("uni_org_bupt", "uni", ["certificate:query", "certificate:issue"]),
    ("edu_org_moe", "edu", ["certificate:query", "certificate:issue", "certificate:revoke", "certificate:list"]),
)


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def send(client, method, path, expected_status, payload=None, token=None, timeout=10):
    headers = {"Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token is not None:
        headers["X-CSRF-Token"] = token
    request = urllib.request.Request(BASE_URL + path, data=body, headers=headers, method=method)
    try:
        response = client.open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        status = response.status
        result = json.load(response)
    check(status == expected_status, f"{method} {path} 预期 {expected_status}，实际 {status}")
    return result


def verify_account(username, role, permissions):
    client = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
    )
    send(client, "GET", "/api/auth/me", 401)
    anonymous = send(client, "GET", "/api/auth/session", 200)
    check(anonymous["authenticated"] is False, "匿名会话状态错误")
    token = anonymous["csrf_token"]
    send(client, "POST", "/api/auth/login", 403, {})
    send(client, "POST", "/api/auth/login", 400, [], token)
    send(client, "POST", "/api/auth/login", 401,
         {"username": username, "password": "x"}, token)
    password = getpass.getpass(f"请输入 {username} 的已设密码：")
    logged_in = send(client, "POST", "/api/auth/login", 200,
                     {"username": username, "password": password}, token)
    check(logged_in["authenticated"] is True, "登录后会话状态错误")
    check(logged_in["user"]["username"] == username, "登录用户不匹配")
    check(logged_in["user"]["role"] == role, "账号角色不匹配")
    check(logged_in["user"]["permissions"] == permissions, "角色权限声明不匹配")
    check(logged_in["csrf_token"] != token, "登录后未更新 CSRF 令牌")
    me = send(client, "GET", "/api/auth/me", 200)
    check(me["user"] == logged_in["user"], "Cookie 会话未正确保持")
    send(client, "POST", "/api/auth/logout", 403, {}, token)
    logged_out = send(client, "POST", "/api/auth/logout", 200,
                      {}, logged_in["csrf_token"])
    check(logged_out["authenticated"] is False, "退出后仍处于登录状态")
    send(client, "GET", "/api/auth/me", 401)
    print(f"PASS {username}：输入校验、错误密码、登录、身份、权限声明、CSRF 和退出")


def main():
    for username, role, permissions in ACCOUNTS:
        verify_account(username, role, permissions)
    print("三个账号认证接口验证通过。证书业务接口的权限拦截将在接口实现后验证。")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, KeyError, ValueError, urllib.error.URLError) as error:
        print(f"FAIL：{error}", file=sys.stderr)
        sys.exit(1)
