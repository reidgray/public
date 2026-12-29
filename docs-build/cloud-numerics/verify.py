"""Check the generated site without relying on network or a browser."""
import hashlib
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

SOURCE = Path(__file__).resolve().parents[2] / "WritingSamples" / "CloudNumerics"

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = set()
        self.headings = []
        self.images = []
        self.fragments = []
        self.classes = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.ids.update([attrs["id"]] if "id" in attrs else [])
        self.classes.extend(attrs.get("class", "").split())
        if re.fullmatch(r"h[1-6]", tag):
            self.headings.append(attrs.get("id"))
        if tag == "a" and attrs.get("href", "").startswith("#"):
            self.fragments.append(unquote(attrs["href"][1:]))
        if tag == "img":
            self.images.append(attrs.get("src", ""))

def digest(path):
    return hashlib.sha256(path.read_bytes()).digest()

def main():
    output = Path(sys.argv[1]).resolve()
    markdown = (SOURCE / "README.md").read_text()
    webpage = Page()
    webpage.feed((output / "index.html").read_text())
    expected_headings = len(re.findall(r"(?m)^#{1,6} +.+$", markdown))
    expected_notes = len(re.findall(r"(?m)^> \[!NOTE\]", markdown))
    expected_code = len(re.findall(r"(?m)^\x60{3}csharp\b", markdown))
    expected_images = re.findall(r"!\[[^\]]*\]\((images/[^)]+)\)", markdown)
    assert len(webpage.headings) == expected_headings, "Heading count mismatch"
    assert webpage.classes.count("admonition") == expected_notes, "Callout count mismatch"
    assert webpage.classes.count("highlight") == expected_code, "C# example count mismatch"
    assert sorted(webpage.images) == sorted(expected_images), "Image reference mismatch"
    for relative in set(expected_images):
        assert digest(output / relative) == digest(SOURCE / relative), f"Image changed: {relative}"
    assert "md-sidebar--primary" in webpage.classes, "Missing left navigation"
    assert "md-sidebar--secondary" in webpage.classes, "Missing right-hand outline"
    assert (output / "search" / "search_index.json").is_file(), "Missing search index"
    broken = sorted({fragment for fragment in webpage.fragments if fragment and fragment not in webpage.ids})
    assert not broken, f"Broken internal links: {broken}"
    print(f"Verified {expected_headings} headings, {expected_notes} notes, "
          f"{expected_code} C# examples, {len(expected_images)} image references "
          f"({len(set(expected_images))} original images), and {len(webpage.fragments)} fragment links.")

if __name__ == "__main__":
    main()
