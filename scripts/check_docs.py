"""Validate versioned package documentation and the public homepage examples."""

import argparse
import re
import time
import tomllib
from html import unescape
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

QUICK_START = Path("docs/quick-start.zh-CN.md")
PUBLISHED_HOMEPAGE = "https://zwh42.github.io/layouttk/"


def code_blocks(markdown, language):
    return [
        code.strip()
        for code in re.findall(
            rf"^```{language}\n(.*?)^```$", markdown, re.MULTILINE | re.DOTALL
        )
    ]


def quick_start_examples(markdown):
    expected = {}
    for language in ("python", "sh"):
        examples = code_blocks(markdown, language)
        if len(examples) != 1:
            raise ValueError(f"Expected one {language} example in {QUICK_START}")
        expected[language] = examples[0]
    return expected


def read_url(url, *, timeout=30):
    request = Request(url, headers={"User-Agent": "layouttk-docs-check"})
    with urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


def check_homepage_html(html, page, homepage, expected):
    blocks = re.findall(
        r"<pre\b[^>]*>\s*<code\b[^>]*>(.*?)</code>\s*</pre>", html, re.DOTALL
    )
    published = {unescape(re.sub(r"<[^>]+>", "", block)).strip() for block in blocks}
    for language, code in expected.items():
        if code not in published:
            raise ValueError(f"The {language} example at {page} differs from {QUICK_START}")
    if f'rel="canonical" href="{page}"' not in html:
        raise ValueError(f"Canonical URL missing at {page}")
    for language, link in (("en", homepage + "en/"), ("zh-CN", homepage)):
        if f'hreflang="{language}" href="{link}"' not in html:
            raise ValueError(f"Missing {language} alternate at {page}")


def check_site_index(text, homepage):
    links = re.findall(r"\]\((https://[^)\s]+)\)", text)
    docs = "https://layouttk.readthedocs.io/"
    if homepage not in links or homepage + "en/" not in links:
        raise ValueError("Project homepage links missing from llms.txt")
    if not any(url.startswith(docs) and "/zh-CN/" in url for url in links):
        raise ValueError("Simplified Chinese manual links missing from llms.txt")
    if not any(url.startswith(docs) and "/zh-CN/" not in url for url in links):
        raise ValueError("English manual links missing from llms.txt")


def check_homepage():
    homepage = PUBLISHED_HOMEPAGE
    expected = quick_start_examples(QUICK_START.read_text(encoding="utf-8"))
    for page in (homepage, homepage + "en/"):
        check_homepage_html(read_url(page), page, homepage, expected)
        print(f"Verified the Python and CLI examples and language links at {page}")
    index = homepage + "llms.txt"
    check_site_index(read_url(index), homepage)
    print(f"Verified homepage and manual links at {index}")


def publication_links():
    cargo = tomllib.loads(Path("Cargo.toml").read_text())["package"]
    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    if project["readme"] != cargo["readme"]:
        raise ValueError("The registries must use the same English README")
    readme = Path(project["readme"]).read_text(encoding="utf-8")
    # The language switch names the Chinese edition in its own language.
    readme = readme.replace('README.zh-CN.md">简体中文</a>', 'README.zh-CN.md">Chinese</a>', 1)
    guides = sorted(Path("docs/en").glob("*.md"))
    documents = [readme, *(p.read_text(encoding="utf-8") for p in guides)]
    if any(re.search(r"[\u3400-\u9fff]", document) for document in documents):
        raise ValueError("Public documentation must be in English")

    urls = set(project["urls"].values())
    version = cargo["version"]
    base = f"https://docs.rs/layouttk/{version}/layouttk/"
    for document in documents:
        for link in re.findall(r"\]\(([^)\s]+)\)", document):
            if link.startswith("#"):
                continue
            if urlsplit(link).scheme != "https":
                raise ValueError(f"Public Markdown link needs an absolute HTTPS URL: {link}")
            urls.add(link)
    urls.update(base + "guides/" + p.stem.replace("-", "_") + "/" for p in guides)
    urls.update((base, base + "guides/"))
    return sorted(u for u in urls if urlsplit(u).hostname == "docs.rs"), version


def target(url, version):
    path = urlsplit(url).path
    source = f"/crate/layouttk/{version}/source/"
    if path.startswith(source):
        relative = path.removeprefix(source)
        return Path(relative or "."), ('id="source-code"' if relative else "Cargo.toml")
    root = f"/layouttk/{version}/layouttk/"
    if not path.startswith(root):
        raise ValueError(f"Link does not point to the release being built: {url}")
    relative = path.removeprefix(root)
    if relative.startswith("guides/") and relative != "guides/":
        name = relative.split("/")[1].replace("_", "-")
        guide = Path("docs/en") / (name + ".md")
        heading = guide.read_text(encoding="utf-8").splitlines()[0].removeprefix("# ")
        marker = heading + "</h2>"
    else:
        marker = 'class="docblock"'
    return Path("target/doc/layouttk") / relative / "index.html", marker


def validate(url, version, online):
    local, marker = target(url, version)
    if online:
        request = Request(url, headers={"User-Agent": "layouttk-release-docs-check"})
        with urlopen(request, timeout=30) as response:
            html = response.read().decode("utf-8")
    elif "/source/" in urlsplit(url).path:
        if not local.exists():
            raise ValueError(f"Documentation links to missing source file: {local}")
        return
    else:
        html = local.read_text(encoding="utf-8")
    if marker not in html:
        raise ValueError(f"Expected document content missing at {url}: {marker}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--online", action="store_true", help="verify live pages on docs.rs")
    mode.add_argument("--homepage", action="store_true", help="verify the live GitHub Pages examples")
    parser.add_argument("--wait", type=int, default=0, help="seconds to allow for docs.rs to build")
    args = parser.parse_args()
    if args.homepage:
        deadline = time.monotonic() + args.wait
        while True:
            try:
                check_homepage()
                return
            except (URLError, TimeoutError, ValueError) as exc:
                if time.monotonic() >= deadline:
                    raise
                print(f"Waiting for the project homepage: {exc}", flush=True)
                time.sleep(20)
    urls, version = publication_links()
    deadline = time.monotonic() + args.wait
    for url in urls:
        while True:
            try:
                validate(url, version, args.online)
                break
            except (URLError, TimeoutError, ValueError) as exc:
                if not args.online or time.monotonic() >= deadline:
                    raise
                print(f"Waiting for {url} ({exc})", flush=True)
                time.sleep(20)
    print(f"Verified {len(urls)} documentation URLs for layouttk {version}")


if __name__ == "__main__":
    main()
