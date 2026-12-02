"""Check staged documentation and record its review in a code commit."""

import re
import subprocess
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import URLError

from check_docs import (
    QUICK_START,
    check_homepage_html,
    check_site_index,
    code_blocks,
    quick_start_examples,
    read_url,
)

REVIEW_EXAMPLE = (
    "Docs-Review: manuals=unchanged readmes=unchanged site=unchanged "
    "Internal refactor with no changes to behavior or examples."
)
REVIEW_FORMAT = re.compile(
    r"manuals=(updated|unchanged)\s+readmes=(updated|unchanged)\s+"
    r"site=(unchanged|release)\s+(.+)"
)
MANUALS = (
    ("English manual", "docs/en/", "docs/en/index.rst"),
    ("Simplified Chinese manual", "docs/zh-CN/", "docs/zh-CN/index.md"),
)
READMES = ("README.md", "README.zh-CN.md")


def git(*args):
    return subprocess.check_output(("git", *args), encoding="utf-8")


def index_text(path):
    result = subprocess.run(
        ("git", "show", f":{path}"), capture_output=True, encoding="utf-8", check=False
    )
    if result.returncode or not result.stdout.strip():
        raise ValueError(f"The Git index needs a nonempty {path}")
    return result.stdout


def is_code(path):
    return (
        path in {"Cargo.toml", "Cargo.lock", "pyproject.toml"}
        or path.startswith((".githooks/", ".github/workflows/", "Formula/"))
        or (
            path.startswith(("src/", "python/", "scripts/", "examples/", "tests/"))
            and Path(path).suffix in {".rs", ".py", ".pyi", ".sh", ".json"}
        )
    )


def review_trailer(message):
    trailers = git("interpret-trailers", "--parse", message).splitlines()
    reviews = [
        value.strip()
        for key, _, value in (line.partition(":") for line in trailers)
        if key.lower() == "docs-review"
    ]
    match = REVIEW_FORMAT.fullmatch(reviews[0]) if len(reviews) == 1 else None
    if match is None:
        raise ValueError(
            "Review user-facing changes and add one Docs-Review trailer with a reason.\n"
            f"  {REVIEW_EXAMPLE}\n"
            "  Use updated for changed manuals or READMEs and release for site follow-up."
        )
    return match.group(1, 2, 3)


def check_local(paths):
    examples = quick_start_examples(index_text(QUICK_START))
    readmes_updated = False
    for path in READMES:
        content = index_text(path)
        for language, code in examples.items():
            if code not in code_blocks(content, language):
                raise ValueError(
                    f"Staged {path} does not match the {language} example in {QUICK_START}"
                )
        changed = path in paths
        readmes_updated |= changed
        print(f"  {path}: {'changed' if changed else 'unchanged'} in staged diff")

    manuals_updated = QUICK_START.as_posix() in paths
    for label, prefix, landing in MANUALS:
        index_text(landing)
        for name in ("getting-started.md", "python-api.md", "command-line.md"):
            index_text(prefix + name)
        changed = sorted(
            path
            for path in paths
            if path.startswith(prefix) and Path(path).suffix in {".md", ".rst"}
        )
        manuals_updated |= bool(changed)
        print(f"  {label}: {', '.join(changed) or 'unchanged in staged diff'}")
    return examples, manuals_updated, readmes_updated


def check_site(homepage, examples):
    pages = (homepage, homepage + "en/", homepage + "llms.txt")

    def audit(url):
        text = read_url(url, timeout=5)
        if url.endswith("/llms.txt"):
            check_site_index(text, homepage)
        else:
            check_homepage_html(text, url, homepage, examples)

    verified = True
    with ThreadPoolExecutor(max_workers=len(pages)) as executor:
        checks = [executor.submit(audit, url) for url in pages]
        for url, check in zip(pages, checks):
            try:
                check.result()
                print(f"  Live site verified: {url}")
            except (URLError, TimeoutError, ValueError) as error:
                verified = False
                print(f"  Live site needs follow-up: {url} ({error})")
    return verified


def main(message):
    paths = set(
        git("diff", "--cached", "--name-only", "--no-renames", "-z").split("\0")
    )
    if not any(map(is_code, paths)):
        return

    print("Documentation impact for staged code changes:")
    examples, manuals_updated, readmes_updated = check_local(paths)
    manuals, readmes, site = review_trailer(message)
    if manuals == "updated" and not manuals_updated:
        raise ValueError("Stage the updated manual before using manuals=updated.")
    if readmes == "updated" and not readmes_updated:
        raise ValueError("Stage the updated README before using readmes=updated.")
    homepage = tomllib.loads(index_text("Cargo.toml"))["package"]["homepage"]
    if not check_site(homepage, examples) and site != "release":
        raise ValueError(
            "Resolve the site mismatch or record site=release with the follow-up in Docs-Review."
        )


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Documentation review: {error}")
