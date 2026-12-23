import pytest
from playwright.sync_api import expect


@pytest.fixture
def search(page, entry):
    page.goto(entry)

    def run(keyword):
        page.get_by_role("searchbox").fill(keyword)
        page.get_by_role("button", name="查询").click()

    return run


def test_search_s01(page, search):
    search(" 北区 ")
    expect(page.get_by_role("listitem")).to_have_text(["北区管道"])


def test_search_s02(page, search):
    search("西区")
    expect(page.get_by_role("listitem")).to_have_count(0)
    expect(page.get_by_role("status")).to_have_text("暂无数据")


def test_search_s03(page, search):
    search("北区")
    expect(page.get_by_role("listitem")).to_have_count(1)
    page.get_by_role("button", name="重置").click()
    expect(page.get_by_role("searchbox")).to_have_value("")
    expect(page.get_by_role("listitem")).to_have_text(["北区管道", "南区焊缝"])
