"""Render aggregate measured client throughput versus concurrency for the three-profile screen."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter


def aggregate_mbps(row):
    """Sum group mean payload rates; all groups share the run's elapsed-time denominator."""
    return sum(group["mean_payload_mbps"] for group in row["groups"])


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--results", type=Path, default=Path("Portfolio/stream-profile-results.json"))
parser.add_argument("--output", type=Path, default=Path("Portfolio/assets/stream-workload-profiles.png"))
args = parser.parse_args()
data = json.loads(args.results.read_text())
rows, info = data["results"], data["experiment"]
profiles = [("light", "Light · 0.5 Mbps", "#76f7ff"),
            ("mixed", "Mixed · 3 rates", "#ffc76e"),
            ("heavy", "Heavy · 2.5 Mbps", "#f7a1b9")]
bg, fg, muted = "#1b3047", "#f7fbff", "#d4e2ef"
fig = plt.figure(figsize=(7.2, 4.1), dpi=160, facecolor=bg)
fig.text(.055, .91, "Concurrent Clients, Different Bitrates", fontsize=18.5, weight="bold", color=fg)
fig.text(.055, .847, f'{info["shaped_mbps"]:.0f} Mbps shaped loopback · {info["startup_limit_ms"]} ms startup target · 5s screen',
         fontsize=11, color=muted)
ax = fig.add_axes([.13, .29, .82, .44], facecolor=bg)
tiers, cap = info["tiers"], info["shaped_mbps"]
max_mbps = max(cap, max(aggregate_mbps(r) for r in rows))
ax.set_xlim(0, max_mbps * 1.10)
ax.set_yscale("log", base=2)
ax.set_ylim(tiers[0] / 1.20, tiers[-1] * 1.23)
ax.yaxis.set_major_locator(FixedLocator([n for n in tiers if n & (n-1) == 0]))
ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: str(int(y))))
ax.set_xlabel("Total client payload throughput (Mbps)", color=fg, fontsize=10, labelpad=6)
ax.set_ylabel("Concurrent clients (log₂ scale)", color=fg, fontsize=10, labelpad=4)
ax.tick_params(colors=muted, labelsize=9)
ax.spines[["top", "right"]].set_visible(False)
for spine in ["left", "bottom"]:
    ax.spines[spine].set_color("#9eb7cd")
ax.grid(True, which="major", color="#9eb7cd", alpha=.22, lw=.7)
ax.axvline(cap, color="#f1f5fa", ls="--", lw=1.1, alpha=.8)
# Draw observed trajectories in concurrency order, never offset coincident measurements.
for profile, label, color in profiles:
    profile_rows = sorted((r for r in rows if r["profile"] == profile), key=lambda r: r["clients"])
    for a, b in zip(profile_rows, profile_rows[1:]):
        both_pass = a["startup_playback_target_met"] and b["startup_playback_target_met"]
        ax.plot([aggregate_mbps(a), aggregate_mbps(b)], [a["clients"], b["clients"]],
                color=color, lw=2 if both_pass else 1.25, ls="-" if both_pass else ":",
                alpha=1 if both_pass else .7, zorder=3)
    for row in profile_rows:
        passed = row["startup_playback_target_met"]
        ax.scatter(aggregate_mbps(row), row["clients"], color=color, s=43 if passed else 36,
                   marker="o" if passed else "x", linewidths=.75 if passed else 1.25,
                   edgecolors=bg if passed else None, zorder=5 if passed else 4)
# The shared fixture budget is a reference, not an acceptance threshold.
ax.text(cap - 1.8, tiers[-1] * 1.08, f"{cap:g} Mbps budget", ha="right", va="center",
        color=fg, fontsize=8.4, bbox=dict(facecolor=bg, edgecolor="none", pad=1))
handles = [Line2D([0], [0], color=c, lw=2.2, label=label) for _, label, c in profiles]
fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(.53, .805), ncol=3,
           frameon=False, fontsize=9.2, labelcolor=fg)
fig.text(.055, .102, "●  Startup + playback target met    ×  Target not met", fontsize=9.8, color=fg, weight="medium")
fig.text(.055, .045, "Mix: 17/47/36% at 0.5/1.5/2.5 Mbps · randomized heavy starts.", fontsize=8.5, color=muted)
args.output.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(args.output, facecolor=bg, dpi=160)
plt.close(fig)
