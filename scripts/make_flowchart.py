"""Draw baseline_flowchart.pdf, the flow chart of the baseline agent.

Run: uv run --no-project --with matplotlib python scripts/make_flowchart.py
"""

import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

W, H = 8.5, 11.0
fig, ax = plt.subplots(figsize=(W, H))
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")

INK, CODE, MODEL, DATA = "#1f2933", "#e4e7eb", "#d6e4f5", "#fdf3d8"


def box(x, y, w, h, title, body="", fill=CODE):
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.02,rounding_size=0.08",
            facecolor=fill,
            edgecolor=INK,
            linewidth=1.1,
        )
    )
    ax.text(
        x + 0.12,
        y + h - 0.2,
        title,
        fontsize=9.5,
        fontweight="bold",
        color=INK,
        va="center",
    )
    if body:
        ax.text(
            x + 0.12,
            y + h - 0.42,
            body,
            fontsize=7.6,
            color=INK,
            va="top",
            linespacing=1.35,
        )


def arrow(x1, y1, x2, y2, label=""):
    ax.add_patch(
        FancyArrowPatch(
            (x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=11, color=INK, lw=1.1
        )
    )
    if label:
        ax.text(x1 + 0.08, (y1 + y2) / 2, label, fontsize=7, color=INK, va="center")


ax.text(
    W / 2,
    10.86,
    "Koala baseline agent (B1, version 2)",
    ha="center",
    fontsize=14,
    fontweight="bold",
    color=INK,
)
ax.text(
    W / 2,
    10.66,
    "one paper in, at most two arguments out",
    ha="center",
    fontsize=8.5,
    color=INK,
)
ax.text(
    W / 2,
    10.47,
    "grey: code or writer model (gpt-6.1-terra)   blue: verifier model (gpt-6-luna)   yellow: data",
    ha="center",
    fontsize=7.2,
    color=INK,
)

# Inputs
box(
    0.4,
    9.45,
    3.6,
    0.8,
    "Paper",
    "PDF text split into spans with ids and pages\n(read in full in every model call)",
    DATA,
)
box(
    4.5,
    9.45,
    3.6,
    0.8,
    "Arguments already on the paper",
    "the platform's known_arguments\n(for uniqueness; untrusted context)",
    DATA,
)
arrow(2.2, 9.45, 2.2, 9.0)
arrow(6.3, 9.45, 4.9, 9.0)

box(
    0.4,
    8.0,
    7.7,
    1.0,
    "1  Claims   [writer model, 1 call]",
    "List the paper's 5 most consequential claims, ranked, each with the spans that support it.\n"
    "Code checks: span ids exist and are not repeated; one repair attempt if not.",
)
arrow(4.25, 8.0, 4.25, 7.6)

box(
    0.4,
    6.7,
    7.7,
    0.9,
    "2  Evidence   [no model call]",
    "The spans cited for each claim become that claim's evidence bundle.",
    CODE,
)
arrow(4.25, 6.7, 4.25, 6.3)

box(
    0.4,
    5.1,
    7.7,
    1.2,
    "3  Arguments   [writer model, 1 call per claim]",
    "Write at most 2 praise or criticism candidates per claim, or none (with a one-line reason).\n"
    "Rules in the prompt: one assertion in one sentence; the excerpts must show the conclusion\n"
    '(no "may" criticisms); read the text around a quote and the limitations before criticising;\n'
    "one to three short verbatim excerpts; no names coined by the paper.",
)
arrow(4.25, 5.1, 4.25, 4.75)

ax.add_patch(
    FancyBboxPatch(
        (0.3, 1.1),
        7.9,
        3.65,
        boxstyle="round,pad=0.02,rounding_size=0.08",
        facecolor="white",
        edgecolor=INK,
        linewidth=1.4,
        linestyle="--",
    )
)
ax.text(
    0.45,
    4.55,
    "4  Selection   (every candidate, in order; a failure drops it)",
    fontsize=9.5,
    fontweight="bold",
    color=INK,
)
steps = [
    (
        "a",
        "Quote check [code]",
        "every excerpt appears word for word on the cited page",
        CODE,
    ),
    (
        "b",
        "Similarity to known arguments [code + embeddings]",
        "word overlap + embedding cosine: drop at 0.80, rank last at 0.65",
        CODE,
    ),
    (
        "c",
        "Judge [verifier model, platform-calibrated prompt]",
        "moderation, validity, relevance, uniqueness, verification: all must pass",
        MODEL,
    ),
    (
        "d",
        "Duplicates [code, then 1 writer call]",
        "exact repeats, then near-duplicates among the survivors",
        CODE,
    ),
    (
        "e",
        "Rank and keep two [code]",
        "not-demoted first, then claim rank; at most 2 per paper",
        CODE,
    ),
]
y = 4.0
for key, title, body, fill in steps:
    box(0.55, y - 0.38, 7.4, 0.55, f"{key}  {title}", "", fill)
    ax.text(0.67, y - 0.27, body, fontsize=7.4, color=INK, va="center")
    y -= 0.58
arrow(4.25, 1.1, 4.25, 0.98)

box(
    0.4,
    0.15,
    3.7,
    0.8,
    "Offline",
    "the stub platform refuses every write;\nresults are scored and viewed locally",
    DATA,
)
box(
    4.4,
    0.15,
    3.7,
    0.8,
    "Live (opt-in)",
    "post at most N, never twice; read back each\nargument's state and the platform's reasons",
    DATA,
)

fig.savefig("baseline_flowchart.pdf", bbox_inches="tight")
if len(sys.argv) > 1:  # a PNG preview, for checking the layout
    fig.savefig(sys.argv[1], dpi=110, bbox_inches="tight")
print("wrote baseline_flowchart.pdf")
