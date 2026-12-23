"""IFEC login acceptance. Keep credentials, cookies and trace bodies out of reports."""
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, TimeoutError as BrowserTimeout


@pytest.fixture
def page(browser, request):
    # No storageState or trace recording on password-bearing pages.
    context = browser.new_context()
    tab = context.new_page()
    tab.set_default_timeout(10000)
    evidence = []
    tab.on("response", lambda r: evidence.append(
        {"endpoint": urlsplit(r.url).path, "status": r.status}
    ) if urlsplit(r.url).path.endswith(("/login", "/getInfo", "/captchaImage")) else None)
    yield tab
    context.close()
    if root := os.getenv("TP_REPORT"):
        out = Path(root) / (request.node.name.split("[")[0] + ".json")
        out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")


@pytest.fixture(scope="module")
def accounts():
    source = Path(__file__).parents[1] / "requirements/login.md"
    result = {}
    for line in source.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"\s*(平台租户|租户)\s+(\S+)\s+(\S+)(?:\s+tenant\s+(\S+))?\s*", line)
        if match:
            _, name, password, tenant = match.groups()
            result[tenant or "platform"] = (name, password)
    return result


def is_login(req):
    return req.method == "POST" and urlsplit(req.url).path.endswith("/login")


@pytest.fixture
def login(page, entry):
    return open_login(page, entry)


def open_login(page, entry):
    with page.expect_response(lambda r: urlsplit(r.url).path.endswith("/captchaImage")) as captcha:
        page.goto(entry, wait_until="domcontentloaded", timeout=30000)
    assert captcha.value.ok and captcha.value.json().get("code") == 200
    button = page.get_by_role("button", name=re.compile(r"登\s*录"))
    expect(button).to_be_visible(timeout=15000)
    return button


def absent_tenant(browser, entry, accounts):
    """Check the test data in a separate platform session before L11."""
    candidate = os.getenv("TP_ABSENT_TENANT", "TPVOID1222")
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,32}", candidate) or candidate in accounts:
        pytest.skip("候选租户编号无效或已存在")
    context = browser.new_context()
    try:
        tab = context.new_page()
        tab.set_default_timeout(10000)
        button = open_login(tab, entry)
        if submit(tab, button, "", "platform", accounts)["code"] != 200:
            pytest.skip("平台会话不可用，无法确认租户是否存在")
        tab.locator(".app-wrapper").wait_for()
        field = tab.get_by_placeholder("输入租户编号")
        if not field.is_visible():
            item = tab.get_by_text("租户管理", exact=True).first
            if not item.is_visible():
                menu = tab.get_by_text("系统管理", exact=True).first
                if menu.is_visible():
                    menu.click()
            item.click()
        field.fill(candidate)
        with tab.expect_response(lambda r: "/system/tenant/list" in r.url
                                 and candidate in r.url) as event:
            field.press("Enter")
        data = event.value.json()
        if data.get("code") != 200 or data.get("total") != 0:
            pytest.skip("无法确认候选编号不存在，请更换 TP_ABSENT_TENANT")
        return candidate
    except BrowserTimeout:
        pytest.skip("租户管理查询超时，未确认测试编号")
    finally:
        context.close()


def test_login_l01(page, login):
    for field in ("租户编号", "账号", "密码"):
        expect(page.get_by_placeholder(field)).to_be_visible()
    expect(page.get_by_placeholder("密码")).to_have_attribute("type", "password")
    expect(login).to_be_enabled()


@pytest.mark.parametrize("name,pwd,errors", [
    ("", "", ["请输入您的账号", "请输入您的密码"]),
    ("", "validation-only", ["请输入您的账号"]),
    ("admin2", "", ["请输入您的密码"]),
], ids=["L02", "L03", "L04"])
def test_login_required(page, login, name, pwd, errors):
    sent = []
    page.on("request", lambda req: sent.append(True) if is_login(req) else None)
    if name or pwd:
        page.get_by_placeholder("租户编号").fill("002")
    page.get_by_placeholder("账号").fill(name)
    page.get_by_placeholder("密码").fill(pwd)
    login.click()
    expect(page.locator(".el-form-item__error")).to_have_text(errors)
    expect(login).to_be_visible()
    assert not sent


def submit(page, button, tenant, account, accounts, wrong=False):
    if page.get_by_placeholder("验证码").is_visible():
        pytest.skip("需完成有效验证码验证")
    if account not in accounts:
        pytest.skip(f"缺少 {account} 测试账号")
    name, password = accounts[account]
    page.get_by_placeholder("租户编号").fill(tenant)
    page.get_by_placeholder("账号").fill(name)
    page.get_by_placeholder("密码").fill("TP_invalid_7" if wrong else password)
    with page.expect_response(lambda r: is_login(r.request)) as event:
        button.click()
    assert event.value.ok
    return event.value.json()


def authenticated(page):
    return any(c["name"] == "Admin-Token" and c["value"] for c in page.context.cookies())


@pytest.mark.parametrize("tenant", ["", "002", "004"], ids=["L05", "L06", "L07"])
def test_login_success(page, login, accounts, tenant):
    account = tenant or "platform"
    with page.expect_response(lambda r: urlsplit(r.url).path.endswith("/getInfo")) as info:
        result = submit(page, login, tenant, account, accounts)
        assert result["code"] == 200, result.get("msg")
    assert info.value.ok
    user = info.value.json()
    assert user["code"] == 200
    assert user["user"]["userName"] == accounts[account][0]
    if tenant:
        assert int(user["tenantId"]) > 0
        assert user["tenantCode"] == tenant
    else:
        assert user["tenantId"] == 0
    expect(login).to_be_hidden(timeout=15000)
    expect(page.locator(".app-wrapper")).to_be_visible(timeout=15000)
    assert authenticated(page)
    print("getInfo verified", account, user["tenantId"], user["user"]["userName"])


@pytest.mark.parametrize("tenant,account,wrong", [
    ("", "002", False),
    ("004", "002", False),
    ("002", "platform", False),
    (None, "platform", False),
    ("002", "002", True),
], ids=["L08", "L09", "L10", "L11", "L12"])
def test_login_denied(page, login, accounts, tenant, account, wrong, browser, entry):
    unknown = tenant is None
    if unknown:
        tenant = absent_tenant(browser, entry, accounts)
    result = submit(page, login, tenant, account, accounts, wrong)
    assert result["code"] != 200
    if result.get("token"):
        pytest.fail("拒绝登录时意外签发令牌")
    reason = result["msg"]
    assert ("租户不存在" if unknown else "用户不存在/密码错误") in reason
    expect(page.locator(".el-notification, .el-message").filter(has_text=reason).first).to_be_visible()
    expect(login).to_be_visible()
    assert not authenticated(page)
    print("拒绝原因", reason)
