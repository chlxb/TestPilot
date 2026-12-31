"""Minimal application-identity client for a single Feishu Base."""

from http.client import HTTPException, HTTPSConnection
import json
import re


from testpilot.core.errors import OperationError as ProbeError, Rejected


def request(stage, path, *, token=None, payload=None, method=None, content_type=None):
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if content_type:
        headers["Content-Type"] = content_type
        body = payload
    else:
        body = json.dumps(payload).encode() if payload is not None else None
    conn = HTTPSConnection("open.feishu.cn", timeout=15)
    try:
        conn.request(method or ("POST" if body else "GET"), "/open-apis/" + path, body, headers)
        response = conn.getresponse()
        trace = response.getheader("X-Tt-Logid", "")
        data = json.loads(response.read())
    except (OSError, HTTPException, ValueError, RecursionError):
        raise ProbeError(f"{stage} 网络异常或响应无效") from None
    finally:
        conn.close()
    code = data.get("code") if isinstance(data, dict) else None
    if type(code) is not int or not 200 <= response.status < 300 or code != 0:
        trace = trace if re.fullmatch(r"[0-9]{8}[A-Fa-f0-9]{8,60}", trace) else "-"
        number = code if type(code) is int else "-"
        message = f"{stage} HTTP {response.status} code={number} log_id={trace}"
        if response.status < 500 and type(code) is int and code != 0:
            raise Rejected(message)
        raise ProbeError(message)
    return data


def authenticate(target):
    data = request("应用鉴权", "auth/v3/tenant_access_token/internal",
                   payload={"app_id": target.app_id, "app_secret": target.secret})
    token = data.get("tenant_access_token")
    if not isinstance(token, str) or not re.fullmatch(r"[!-~]+", token):
        raise ProbeError("应用鉴权响应缺少有效令牌")
    return token
