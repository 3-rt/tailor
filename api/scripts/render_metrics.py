"""Render the edit-distance figure from the aggregate metrics JSON.

Hand-written SVG rather than matplotlib. For a handful of points a plotting library is the wrapper,
not the direct path: it adds a heavyweight dev dependency, embeds font references that may not
resolve on another machine, and gives less control over the product palette. Output is byte-for-byte
deterministic, so re-running does not churn the committed file.

Reads only the aggregate JSON, which by construction carries no identifiers, so this script cannot
leak anything even by accident.
"""

import argparse
import json
from pathlib import Path

W, H = 1200, 675
PAD_L, PAD_R, PAD_T, PAD_B = 110, 60, 120, 130
# Keeps the first and last point off the axis ends, so their value labels are not flush against the
# edge of the image.
INSET = 46

PAPER = "#faf7f0"
INK = "#232022"
MUTED = "#6b6560"
RUST = "#a8471f"
MOSS = "#4a5d3a"
LINE = "#e0d9cc"
SERIF = "Georgia, 'Times New Roman', serif"


def render(metrics: dict) -> str:
    edits = metrics.get("edits")
    if not edits:
        raise SystemExit(
            "no edits section in the metrics JSON: "
            f"{metrics.get('edits_unavailable_reason', 'reason not stated')}"
        )

    points = edits["points"]
    n = len(points)
    plot_w = W - PAD_L - PAD_R
    plot_h = H - PAD_T - PAD_B

    # Fixed 0-100% axis. Scaling to the data would make an unchanged series look dramatic.
    def x_of(ordinal: int) -> float:
        if n == 1:
            return PAD_L + plot_w / 2
        span = plot_w - 2 * INSET
        return PAD_L + INSET + span * (ordinal - 1) / (n - 1)

    def y_of(fraction: float) -> float:
        return PAD_T + plot_h * (1 - fraction)

    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
            f'width="{W}" height="{H}" role="img">'
        ),
        f'<rect width="{W}" height="{H}" fill="{PAPER}"/>',
        (
            f'<text x="{PAD_L}" y="56" font-family="{SERIF}" font-size="30" fill="{INK}">'
            "Accepted-answer edit distance over time</text>"
        ),
        (
            f'<text x="{PAD_L}" y="86" font-family="{SERIF}" font-size="16" fill="{MUTED}">'
            "How far Basil&#8217;s accepted wording landed from the drafted answer, "
            "as a share of the longer text</text>"
        ),
    ]

    # Horizontal gridlines every 20%.
    for pct in range(0, 101, 20):
        y = y_of(pct / 100)
        parts.append(
            f'<line x1="{PAD_L}" y1="{y:.1f}" x2="{W - PAD_R}" y2="{y:.1f}" '
            f'stroke="{LINE}" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{PAD_L - 14}" y="{y + 5:.1f}" text-anchor="end" '
            f'font-family="{SERIF}" font-size="15" fill="{MUTED}">{pct}%</text>'
        )

    # Connecting line, deliberately light: it guides the eye without implying a fitted trend.
    path = " ".join(
        f"{'M' if i == 0 else 'L'}{x_of(p['ordinal']):.1f},"
        f"{y_of(p['normalized_distance']):.1f}"
        for i, p in enumerate(points)
    )
    parts.append(
        f'<path d="{path}" fill="none" stroke="{RUST}" stroke-width="2" '
        'stroke-opacity="0.45"/>'
    )

    any_memory = any(p["applied_memory_count"] for p in points)
    for p in points:
        x, y = x_of(p["ordinal"]), y_of(p["normalized_distance"])
        applied = p["applied_memory_count"]
        fill = MOSS if applied else PAPER
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8" fill="{fill}" '
            f'stroke="{RUST if not applied else MOSS}" stroke-width="2.5"/>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{y - 20:.1f}" text-anchor="middle" '
            f'font-family="{SERIF}" font-size="16" fill="{INK}">'
            f'{p["normalized_distance"] * 100:.1f}%</text>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{H - PAD_B + 28:.1f}" text-anchor="middle" '
            f'font-family="{SERIF}" font-size="15" fill="{MUTED}">'
            f'edit {p["ordinal"]}</text>'
        )

    parts.append(
        f'<line x1="{PAD_L}" y1="{H - PAD_B}" x2="{W - PAD_R}" y2="{H - PAD_B}" '
        f'stroke="{INK}" stroke-width="1.5"/>'
    )

    # One sentence per line. A single joined line overflows the viewBox and clips, and these caveats
    # are the difference between an honest figure and an overclaimed one, so they cannot be trimmed.
    footnotes = [f"n = {n} accepted edits."]
    if n < 5:
        footnotes[0] += " No trend line is fitted below five points."
    if any_memory:
        footnotes.append("Filled points had learned memories applied to the draft.")
    else:
        footnotes.append(
            "No learned memory was applied to any of these drafts, so the direction is not"
        )
        footnotes.append("evidence that the memory loop caused it.")

    baseline = H - 30 - 22 * (len(footnotes) - 1)
    for index, note in enumerate(footnotes):
        parts.append(
            f'<text x="{PAD_L}" y="{baseline + 22 * index}" font-family="{SERIF}" '
            f'font-size="15" fill="{MUTED}">{note}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    svg = render(json.loads(args.metrics.read_text()))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(svg)
    print(f"wrote {args.out} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
