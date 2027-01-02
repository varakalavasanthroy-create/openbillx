"""Check the self-contained Pages artifact and its stable release links."""

from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/varakalavasanthroy-create/openbillx"
SITE = ROOT / "docs/site"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag in {"script", "iframe", "object", "embed", "form"} or "src" in values:
            raise ValueError("Unexpected active content")
        if tag == "link" and values.get("href") != "site.css":
            raise ValueError("Unexpected stylesheet")
        if tag == "a":
            self.urls.add(values["href"])
        if "id" in values:
            self.ids.add("#" + values["id"])


def main():
    if sorted(p.name for p in SITE.iterdir() if p.is_file() and not p.is_symlink()) != [
        "index.html", "site.css",
    ] or len(list(SITE.iterdir())) != 2:
        raise ValueError("Only reviewed static files may be deployed")
    css = (SITE / "site.css").read_text().lower()
    if "@import" in css or "url(" in css:
        raise ValueError("Remote styles or assets are forbidden")
    links = Links()
    links.feed((SITE / "index.html").read_text())
    for url in links.urls:
        if url not in links.ids and url != REPO and not url.startswith((REPO + "/", REPO + "#")):
            raise ValueError(f"Invalid destination {url}")
    readme = (ROOT / "README.md").read_text()
    workflow = (ROOT / ".github/workflows/release-artifacts.yml").read_text()
    for file in ["openbillx-pos-agent-windows-x64.exe", "SHA256SUMS.txt",
                 *(f"openbillx-{role}-{suffix}" for role in ("merchant", "consumer")
                   for suffix in ("android-arm64.apk", "ios-simulator.tar.gz"))]:
        url = REPO + "/releases/latest/download/" + file
        if url not in links.urls or f"]({url})" not in readme or file not in workflow:
            raise ValueError("Missing asset " + file)
    print("Verified standalone Pages files, internal anchors and six release destinations.")


if __name__ == "__main__":
    main()
