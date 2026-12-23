"""Run sequentially with TP_PROJECT_WRITE=1 and TP_LEDGER, on the local test site only."""
import json
import os
import re
import uuid
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from playwright.sync_api import expect

from projects.ifec.tests.test_login import accounts, open_login, submit

pytestmark = pytest.mark.skipif(
    os.getenv("TP_PROJECT_WRITE") != "1", reason="需指定 TP_PROJECT_WRITE=1 才能创建临时项目"
)


def sample(path):
    with zipfile.ZipFile(path) as book:
        def xml(file):
            return ET.fromstring(re.sub(b' xmlns="[^"]+"', b'', book.read(file)))
        strings = [''.join(x.itertext()) for x in xml('xl/sharedStrings.xml')]
        def cell(c):
            value = c.findtext('v', '')
            return strings[int(value)] if c.get('t') == 's' else value
        rows = [{re.sub(r'\d', '', c.get('r')): cell(c) for c in row}
                for row in xml('xl/worksheets/sheet1.xml').findall('sheetData/row')]
    assert [rows[0][k] for k in 'BCMUW'] == [
        'PROJ_NO', 'PROJ_DESC', 'ORG_DESC', 'PROJ_LOCATION', 'PROJ_CATEGORY']
    return next(x for x in rows[1:] if all(x.get(k, '').strip() for k in 'BCMUW')
                and len(x['B']) < 11 and len(x['C']) < 50)


class Projects:
    def __init__(self, page, url):
        self.p = page
        self.url = url
        self.out = Path(os.environ['TP_REPORT'])
        self.tag = 'TP' + uuid.uuid4().hex[:8]
        self.r = sample(os.environ['TP_LEDGER'])
        self.code = self.tag + '-' + self.r['B']
        self.title = self.tag + '_' + self.r['C']
        self.dlg = page.locator('.el-dialog:visible')
        self.drawer = page.locator('.el-drawer:visible')
        self.zone = page.get_by_role('region', name='筛选条件')
        self.row = page.locator('tr.el-table__row').filter(has_text=self.code)
        self.events = []
        self.created = False
        page.on('pageerror', lambda e: self.events.append(['pageerror', str(e)[:100]]))
        page.on('response', self.log)

    def log(self, response):
        if '/system/project' in response.url:
            self.events.append([response.request.method, response.url.split('?')[0], response.status])

    def shot(self, name):
        self.p.wait_for_timeout(380)
        self.p.screenshot(path=self.out / (name + '.png'))
        (self.out / 'events.json').write_text(json.dumps(self.events, ensure_ascii=False, indent=2), encoding='utf8')

    def button(self, name):
        self.p.get_by_role('button', name=name, exact=True).first.click()
        self.p.wait_for_timeout(360)

    def load(self):
        self.p.goto(self.url)
        expect(self.p.locator('tr.el-table__row').first).to_be_visible(timeout=15000)
        self.p.wait_for_timeout(450)

    def total(self):
        return int(re.search(r'(\d+)\s*个\s*项目总数', self.p.locator('main').inner_text()).group(1))

    def check(self, count):
        expect(self.p.locator('main')).to_contain_text(re.compile(rf'(?<!\d){count}\s*个\s*项目总数'))
        if count:
            expect(self.p.get_by_text(f'共 {count} 条', exact=True)).to_be_visible()
        else:
            expect(self.p.get_by_text('暂无数据', exact=True)).to_be_visible()

    def fill(self, key, value):
        self.dlg.get_by_placeholder(key).fill(value)

    def action(self, key):
        self.row.get_by_role('button', name=key).click()
        self.p.wait_for_timeout(500)

    def expand(self):
        if self.p.get_by_role('button', name='展开筛选').is_visible():
            self.button('展开筛选')

    def query(self, key, value, enter=False):
        self.expand()
        box = self.p.get_by_role('textbox', name=key, exact=True)
        box.fill(value)
        if enter:
            box.press('Enter')
        else:
            self.button('查询')
        self.p.wait_for_timeout(450)

    def find(self):
        self.load()
        self.query('项目号', self.code)
        expect(self.row).to_have_count(1)
        expect(self.row).to_contain_text(self.tag)

    def cleanup(self):
        self.find()
        cells = [s.strip() for s in self.row.locator('td').all_inner_texts()]
        assert self.title in self.row.inner_text() and self.code in cells and cells[-2] == '0'
        self.action('删除')
        box = self.p.locator('.el-message-box:visible')
        expect(box).to_contain_text(self.title)
        with self.p.expect_response(lambda r: r.request.method == 'DELETE' and '/system/project/' in r.url) as res:
            box.get_by_role('button', name=re.compile('确')).click()
        assert res.value.json()['code'] == 200
        self.load()
        self.check(self.base)
        expect(self.row).to_have_count(0)
        self.shot('cleanup')


@pytest.fixture(scope='module')
def app(browser, entry, accounts):
    assert entry in ['http://localhost:8090/data-center/project', 'http://127.0.0.1:8090/data-center/project']
    ctx = browser.new_context(viewport={'width': 1440, 'height': 950})
    page = ctx.new_page()
    page.set_default_timeout(7500)
    try:
        button = open_login(page, entry.split('/data-center')[0] + '/login')
        result = submit(page, button, '', 'platform', accounts)
        assert result['code'] == 200
        expect(button).to_be_hidden(timeout=15000)
        a = Projects(page, entry)
        a.load()
        a.base = a.total()
        a.other = a.p.locator('tr.el-table__row').first.locator('td').nth(1).inner_text().strip()
        print('Test data:', a.code, 'baseline:', a.base)
        try:
            yield a
        finally:
            if a.created:
                a.cleanup()
    finally:
        ctx.close()


@pytest.fixture
def ui(app, request):
    yield app
    app.shot(request.node.name)


def test_project_p01(ui):
    ui.button('刷新')
    ui.expand()
    ui.button('收起筛选')
    ui.check(ui.base)


def test_project_p02(ui):
    ui.button('新建项目')
    start = len(ui.events)
    ui.button('确定')
    expect(ui.dlg.locator('.el-form-item__error')).to_have_count(2)
    ui.shot('required')
    ui.button('取消')
    assert not ui.events[start:], ui.events[start:]


@pytest.fixture(scope='module')
def created(app):
    a = app
    a.load()
    a.button('新建项目')
    for k, v in [('项目号', a.code), ('项目全称', a.title), ('所属项目部', a.r['M']),
                 ('项目所在地', a.r['U']), ('请输入类别或台账代码', a.r['W']), ('项目备注', a.tag)]:
        a.fill(k, v)
    a.shot('create')
    with a.p.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/system/project')) as res:
        a.button('确定')
    assert res.value.json()['code'] == 200
    a.created = True
    return a


def test_project_p03(ui, created):
    ui.check(ui.base + 1)
    ui.find()
    ui.check(1)
    expect(ui.row).to_contain_text(ui.title)


def test_project_p04(ui, created):
    ui.find()
    ui.action('编辑')
    ui.fill('项目全称', ui.title + '-修订')
    ui.fill('项目备注', '回归' + ui.tag)
    ui.button('确定')
    expect(ui.dlg).to_have_count(0)
    ui.find()
    ui.action('编辑')
    try:
        for k,v in [('项目全称', ui.title+'-修订'), ('项目备注','回归'+ui.tag),
                    ('项目号',ui.code), ('所属项目部',ui.r['M']), ('项目所在地',ui.r['U']),
                    ('请输入类别或台账代码',ui.r['W'])]:
            expect(ui.dlg.get_by_placeholder(k)).to_have_value(v)
        ui.shot('edit')
    finally:
        ui.button('取消')


def test_project_p05(ui, created):
    ui.find()
    ui.action('编辑')
    previous = ui.dlg.get_by_placeholder('项目全称').input_value()
    ui.fill('项目全称', '取消'+ui.tag)
    ui.button('取消')
    ui.action('编辑')
    expect(ui.dlg.get_by_placeholder('项目全称')).to_have_value(previous)
    ui.button('取消')


def test_project_p06(ui, created):
    ui.find()
    ui.check(1)
    ui.query('项目全称','无匹配'+ui.tag)
    ui.check(0)
    ui.shot('empty')
    ui.button('重置')
    ui.check(ui.base+1)


def test_project_p07(ui, created):
    ui.load()
    for k,v in [('项目全称',ui.tag), ('所属项目部',ui.r['M']), ('项目所在地',ui.r['U'])]:
        ui.query(k,v,k=='项目全称')
        expect(ui.row).to_be_visible()
        ui.shot('query-'+k)
        ui.button('重置')
        ui.check(ui.base+1)


def advanced(a):
    a.p.get_by_role('button', name=re.compile('高级筛选')).first.click()
    a.p.wait_for_timeout(350)


def condition(a, i, value):
    a.button('添加条件')
    a.zone.get_by_role('combobox',name='筛选字段').nth(i).click()
    a.p.locator('.el-select-dropdown__item:visible').filter(has_text=re.compile('^项目号$')).first.click()
    a.zone.get_by_role('textbox', name='筛选值').nth(i).fill(value)


def test_project_p08(ui, created):
    ui.load()
    advanced(ui)
    condition(ui,0,'')
    ui.button('应用')
    expect(ui.zone).to_contain_text('请填写第 1 条条件的有效筛选值')
    ui.check(ui.base+1)


def test_project_p09(ui, created):
    ui.load()
    advanced(ui)
    condition(ui,0,ui.code)
    ui.button('应用')
    ui.check(1)
    expect(ui.row).to_be_visible()
    ui.shot('one')
    advanced(ui)
    condition(ui,1,ui.other)
    ui.button('应用')
    ui.check(0)
    expect(ui.p.locator('main')).to_contain_text('满足所有条件')


def test_project_p10(ui, created):
    ui.load()
    advanced(ui)
    condition(ui,0,ui.code)
    condition(ui,1,ui.other)
    ui.zone.get_by_text('所有条件',exact=True).first.click()
    ui.p.locator('.el-select-dropdown__item:visible').filter(has_text='任一').first.click()
    ui.button('应用')
    ui.check(2)
    expect(ui.row).to_be_visible()
    expect(ui.p.locator('tr.el-table__row').get_by_text(ui.other,exact=True).first).to_be_visible()
    ui.shot('any')
    advanced(ui)
    ui.button('清空条件')
    if ui.zone.is_visible():
        ui.button('应用')
    ui.check(ui.base+1)


def test_project_p11(ui):
    ui.load()
    headers = ui.p.locator('th:visible')
    original = headers.all_inner_texts()
    try:
        ui.button('列设置')
        for col in ['项目简称','备注']:
            ui.drawer.get_by_text(col,exact=True).first.click()
        ui.drawer.get_by_role('button',name=re.compile('调整项目所在地的顺序')).press('ArrowUp')
        ui.button('确定')
        changed = headers.all_inner_texts()
        assert '项目简称' not in changed and '备注' in changed
        assert changed.index('项目所在地') < changed.index('所属项目部')
        ui.load()
        assert headers.all_inner_texts() == changed
        ui.shot('columns')
    finally:
        if not ui.drawer.is_visible():
            ui.button('列设置')
        ui.button('恢复默认')
        if ui.drawer.is_visible():
            ui.button('确定')
        assert headers.all_inner_texts() == original


def test_project_p12(ui, created):
    ui.find()
    ui.action('编辑')
    expect(ui.dlg.get_by_placeholder('业主单位')).to_have_value('')
    ui.button('取消')
    with ui.p.expect_response(lambda r: r.request.method=='GET' and re.search(r'/system/project/[0-9]+$', r.url)) as res:
        ui.action('详情')
    data = res.value.json()['data']
    assert data['projectCode']==ui.code and not data.get('ownerUnit')
    detail = ui.drawer.inner_text()
    owner = detail.split('业主单位')[1].split('施工单位')[0].strip()
    assert owner in ('-', '—', ''), f'业主未录入，详情显示 {owner}，空值规则待产品确认'


def test_project_p13(ui, created):
    ui.find()
    ui.action('编辑')
    for key in ['业主单位','施工单位']:
        ui.fill(key,ui.tag+key)
    ui.button('确定')
    expect(ui.dlg).to_have_count(0)
    ui.find()
    ui.action('详情')
    for text in (ui.tag+'业主单位',ui.tag+'施工单位',ui.title,ui.code,ui.r['M'],ui.r['U'],ui.r['W'],ui.tag):
        expect(ui.drawer).to_contain_text(text)
    if '修订' in ui.row.inner_text():
        expect(ui.drawer).to_contain_text(ui.title+'-修订')
        expect(ui.drawer).to_contain_text('回归'+ui.tag)


def test_project_p14(ui, created):
    ui.find()
    ui.action('详情')
    expect(ui.drawer).to_contain_text('暂无回流样本')
    expect(ui.drawer).to_contain_text(re.compile(r'底片数量\s*0'))
    ui.shot('detail')
    ui.p.keyboard.press('Escape')
    expect(ui.drawer).not_to_be_visible()
    ui.button('刷新')
    expect(ui.row).to_be_visible()
