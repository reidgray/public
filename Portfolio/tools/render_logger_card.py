"""Draw the logger's single-record anatomy and default severity inclusion diagram.

Run from repository root. Requires Inkscape for PNG rendering.
The sample is an actual one-line file generated with GlidePhaseLogger 0.3.1
and a synthetic trusted event. No production log data is used.
"""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
RECORD = re.compile(r"(?P<timestamp>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (?P<severity>DEBUG|INFO|WARNING|ERROR|CRITICAL) (?P<app>\[[^\]]+\]) (?P<event>[\w-]+:) (?P<message>.+?) (?P<seq>\| seq=\d+)")


def build_svg(sample):
    match = RECORD.fullmatch(sample.rstrip("\n"))
    if not match or len(sample.splitlines()) != 1:
        raise ValueError("Expected exactly one formatted GlidePhaseLogger record")
    line = match.group()
    if len(line) > 68:
        raise ValueError("Use a compact one-line sample for the thumbnail")
    start, advance = 49, 15.1
    colors = {"timestamp": "#82e6ff", "severity": "#ffc66d", "message": "#f9abba"}
    # Direct callouts and code spans use the exact parser offsets, never guessed columns.
    labels, segments = [], []
    for name, label in (("timestamp", "Timestamp (UTC)"), ("severity", "Severity tag"), ("message", "Message")):
        left, right = (start + advance * p for p in match.span(name))
        middle = (left + right) / 2
        label_x = middle
        labels.append(f'<rect x="{left-5:.1f}" y="147" width="{right-left+10:.1f}" height="40" rx="5" fill="{colors[name]}" opacity=".13"/>')
        labels.append(f'<text x="{label_x:.1f}" y="115" text-anchor="middle" fill="{colors[name]}" font-size="25" font-weight="700">{label}</text>')
        labels.append(f'<path d="M{label_x:.1f} 122 V143" fill="none" stroke="{colors[name]}" stroke-width="2.5" marker-end="url(#arrow-{name})"/>')
    previous = 0
    for name in ("timestamp", "severity", "message"):
        a, b = match.span(name)
        for l, r, col in ((previous,a,"#dce8f2"), (a,b,colors[name])):
            if l < r:
                segments.append(f'<text x="{start+advance*l:.2f}" y="176" fill="{col}" font-family="DejaVu Sans Mono, monospace" font-size="25" xml:space="preserve">{escape(line[l:r])}</text>')
        previous = b
    segments.append(f'<text x="{start+advance*previous:.2f}" y="176" fill="#dce8f2" font-family="DejaVu Sans Mono, monospace" font-size="25" xml:space="preserve">{escape(line[previous:])}</text>')
    arrows = "".join(f'<marker id="arrow-{key}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{color}"/></marker>' for key,color in colors.items())
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1152 656" width="1152" height="656" role="img" aria-labelledby="logger-diagram-title logger-diagram-desc">
<title id="logger-diagram-title">Log Record Detail and Severity Controls</title>
<desc id="logger-diagram-desc">Actual synthetic log record: {escape(line)}. The timestamp, severity and message have labeled callouts. Nested sets show that development accepts DEBUG and above; standard accepts INFO and above; production accepts CRITICAL only. Fatal-only shares production's threshold but writes stderr only.</desc>
<defs>{arrows}</defs>
<rect width="1152" height="656" rx="0" fill="#182d43"/>
<g font-family="DejaVu Sans, sans-serif" fill="#f4f8ff">
<text x="41" y="59" font-size="38" font-weight="700">Log Record Detail and Severity Controls</text>
<rect x="34" y="137" width="1084" height="66" rx="10" fill="#0c192a" stroke="#3b526b" stroke-width="2"/>
{''.join(labels)}
{''.join(segments)}
<text x="44" y="247" font-size="25" font-weight="700" fill="#e5effa">Which records are emitted?</text>
<!-- The areas represent inclusive threshold sets, not record volume. -->
<ellipse cx="576" cy="418" rx="530" ry="145" fill="#254a61" stroke="#82e6ff" stroke-width="3"/>
<ellipse cx="701" cy="418" rx="365" ry="118" fill="#345467" stroke="#a4d9e7" stroke-width="2.5"/>
<ellipse cx="924" cy="418" rx="124" ry="81" fill="#624557" stroke="#f9abba" stroke-width="3"/>
<text x="181" y="425" text-anchor="middle" font-size="31" font-weight="700" fill="#82e6ff">DEBUG</text>
<g text-anchor="middle" font-size="29" font-weight="700" fill="#e5effa">
<text x="578" y="373">INFO</text>
<text x="578" y="429">WARNING</text>
<text x="578" y="485">ERROR</text>
</g>
<text x="924" y="426" text-anchor="middle" font-size="29" font-weight="700" fill="#f9abba">CRITICAL</text>
<!-- Leaders point to the actual threshold level rather than a generic profile region. -->
<path d="M181 575 V441" stroke="#82e6ff" stroke-width="3" fill="none" marker-end="url(#arrow-timestamp)"/>
<path d="M924 575 V441" stroke="#f9abba" stroke-width="3" fill="none" marker-end="url(#arrow-message)"/>
<g text-anchor="middle" font-size="26" font-weight="700">
<text x="182" y="605" fill="#82e6ff">DEVELOPMENT</text>
<text x="578" y="605" fill="#dce8f2">STANDARD</text>
<text x="924" y="605" fill="#f9abba">PRODUCTION</text>
</g>
<g text-anchor="middle" font-size="22" fill="#dce8f2">
<text x="182" y="634">DEBUG and above</text>
<text x="578" y="634">INFO and above</text>
<text x="924" y="634">CRITICAL only</text>
</g>
</g>
</svg>'''


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--sample", type=Path, default=ROOT/"logger-sample.log")
    p.add_argument("--output", type=Path, default=ROOT/"assets/logger-anatomy.png")
    p.add_argument("--svg", type=Path, help="Optional SVG source export")
    args = p.parse_args()
    svg = build_svg(args.sample.read_text())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as d:
        source = Path(d)/"logger.svg"
        source.write_text(svg)
        subprocess.run(["inkscape", str(source), "--export-type=png",
                        f"--export-filename={args.output.resolve()}"], check=True)
    if args.svg:
        args.svg.write_text(svg)


if __name__ == "__main__":
    main()
