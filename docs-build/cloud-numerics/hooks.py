"""Render GitHub note callouts as Material admonitions without editing source."""
import re

NOTE = re.compile(r"(?m)^> \[!NOTE\][ \t]*\n((?:>[^\n]*(?:\n|$))+)")

def on_page_markdown(markdown, **kwargs):
    def render(match):
        body = match.group(1).splitlines()
        lines = [line.removeprefix(">").removeprefix(" ") for line in body]
        return '!!! note\n' + '\n'.join("    " + line if line else "" for line in lines) + '\n'
    return NOTE.sub(render, markdown)
