from playwright.sync_api import expect


def observe(page, actions):
    if not page.get_by_placeholder("账号").is_visible():
        return
    remember = page.get_by_role("checkbox", name="记住密码")
    if remember.count() != 1:
        actions.append("未定位到唯一的记住密码选项，未交互")
        return
    before = remember.is_checked()
    label = page.get_by_text("记住密码", exact=True)
    for target in (not before, before):
        label.click()
        expect(remember).to_be_checked(checked=target)
        actions.append({"记住密码": remember.is_checked()})
