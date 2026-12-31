"""Shared artifact destinations for pytest-based runs."""


def report_arguments(out):
    return [
        "--screenshot=only-on-failure", "--output", str(out / "evidence"),
        "--html", str(out / "report.html"), "--self-contained-html",
        "--junitxml", str(out / "results.xml"),
    ]
