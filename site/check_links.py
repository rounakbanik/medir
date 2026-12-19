"""Validate local links, deep links and repo destinations in the Pages output."""

import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.ids = set()
        content = path.read_text()
        if any(t in content for t in ("__DATA__", "__REV__", "__TASKS__", "__REPO__")):
            raise ValueError(f"Unfilled template slot in {path.name}")
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("href", "src"):
                self.links.append(value)
            if name == "id":
                self.ids.add(value)


def verify(output):
    pages = {p.resolve(): Page(p) for p in output.rglob("*.html")}
    count = 0
    for path, page in pages.items():
        for link in page.links:
            url = urlsplit(link)
            address = unquote(url.path)
            if url.netloc:
                if url.scheme != "https" or url.hostname in {"localhost", "127.0.0.1"}:
                    raise ValueError(f"Unexpected destination {link}")
                if url.netloc == "github.com" and address.startswith("/rounakbanik/medir/"):
                    parts = address.split("/", 5)
                    if len(parts) == 6 and parts[3] in ("edit", "blob", "tree"):
                        if not (ROOT / parts[-1]).exists():
                            raise ValueError(f"Repository file missing for {link}")
                continue
            dest = (path.parent / address).resolve() if address else path
            if dest.is_dir():
                dest = dest / "index.html"
            if not dest.is_relative_to(output) or not dest.is_file():
                raise ValueError(f"{path.name} has a broken link to {link}")
            if dest in pages and url.fragment and url.fragment not in pages[dest].ids:
                raise ValueError(f"Missing section {link}")
            count += 1
    print(f"Verified {count} internal links in {len(pages)} public pages.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
