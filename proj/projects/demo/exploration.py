from playwright.sync_api import expect


def observe(page, actions):
    box = page.get_by_role("searchbox")
    items = page.get_by_role("listitem")
    initial = items.all_text_contents()
    for keyword in ("管道", "不存在", ""):
        box.fill(keyword)
        page.get_by_role("button", name="查询").click()
        actions.append({"query": keyword, "rows": items.all_text_contents()})
    expect(items).to_have_text(initial)
