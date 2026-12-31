"""Acceptance runs must select generated checks explicitly."""


def validate_selection(keyword, parser):
    if not keyword:
        parser.error("验收请用 -k 指定 Codex 已生成的用例")
