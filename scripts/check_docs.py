"""Validate the versioned documentation links used by both public package pages."""

import argparse
import re
import time
import tomllib
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def publication_links():
    cargo = tomllib.loads(Path("Cargo.toml").read_text())["package"]
    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    if project["readme"] != cargo["readme"]:
        raise ValueError("The registries must use the same English README")
    readme = Path(project["readme"]).read_text(encoding="utf-8")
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
    parser.add_argument("--online", action="store_true", help="verify live pages on docs.rs")
    parser.add_argument("--wait", type=int, default=0, help="seconds to allow for docs.rs to build")
    args = parser.parse_args()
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
