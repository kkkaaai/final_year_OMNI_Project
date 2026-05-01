#!/usr/bin/env python3
"""
Generate presentation-ready visualizations of OMNI-FT training data.

Creates a multi-panel figure showing:
  1. Action type distribution (horizontal bar chart)
  2. Category breakdown (donut chart)
  3. Dataset stats summary
  4. Example commands per category

Usage:
    python visualize_presentation.py                        # Show plot
    python visualize_presentation.py --save slides.png      # Save to file
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Category groupings
# ---------------------------------------------------------------------------

CATEGORIES = {
    "System": ["system_open_url", "system_open", "system_type", "system_key", "system_switch"],
    "Browser": ["browser_navigate", "browser_click", "browser_fill", "browser_wait"],
    "Accessibility": ["ax_click", "ax_focus", "ax_read"],
    "Vision": ["vision_analyze", "vision_click"],
    "Memory": ["memory_search", "memory_store"],
    "Completion": ["done", "ask_user", "wait_for", "observe_only", "generate_text"],
}

CATEGORY_COLORS = {
    "System": "#4A90D9",
    "Browser": "#E8A838",
    "Accessibility": "#50C878",
    "Vision": "#E85D75",
    "Memory": "#9B59B6",
    "Completion": "#95A5A6",
}

ACTION_TO_CATEGORY = {}
for cat, actions in CATEGORIES.items():
    for a in actions:
        ACTION_TO_CATEGORY[a] = cat


def analyze_data(data_dir: Path):
    """Parse training data and return stats."""
    action_counts = Counter()
    category_counts = Counter()
    example_commands = defaultdict(list)
    total = 0
    multi_turn = 0

    for split in ["train.jsonl", "val.jsonl"]:
        path = data_dir / split
        if not path.exists():
            continue
        with open(path) as f:
            for line in f:
                ex = json.loads(line)
                msgs = ex.get("messages", [])
                total += 1

                assistants = [m for m in msgs if m["role"] == "assistant"]
                if len(assistants) > 1:
                    multi_turn += 1

                # Extract user command
                user_msg = next((m["content"] for m in msgs if m["role"] == "user"), "")
                cmd = ""
                if "User command:" in user_msg:
                    cmd = user_msg.split("User command:")[1].split("\n")[0].strip().strip("'")

                for m in assistants:
                    try:
                        c = json.loads(m["content"])
                        at = c.get("action_type", "unknown")
                        action_counts[at] += 1
                        cat = ACTION_TO_CATEGORY.get(at, "Other")
                        category_counts[cat] += 1
                        if cmd and len(example_commands[at]) < 2:
                            example_commands[at].append(cmd[:60])
                    except (json.JSONDecodeError, KeyError):
                        pass

    train_count = 0
    val_count = 0
    if (data_dir / "train.jsonl").exists():
        with open(data_dir / "train.jsonl") as f:
            train_count = sum(1 for _ in f)
    if (data_dir / "val.jsonl").exists():
        with open(data_dir / "val.jsonl") as f:
            val_count = sum(1 for _ in f)

    return {
        "action_counts": action_counts,
        "category_counts": category_counts,
        "example_commands": dict(example_commands),
        "total": total,
        "multi_turn": multi_turn,
        "single_turn": total - multi_turn,
        "train_count": train_count,
        "val_count": val_count,
        "num_action_types": len(action_counts),
    }


def build_figure(stats, save_path=None):
    """Build the multi-panel presentation figure."""
    import matplotlib
    matplotlib.use("Agg" if save_path else "TkAgg")
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec

    fig = plt.figure(figsize=(22, 12), facecolor="#1a1a2e")
    gs = gridspec.GridSpec(2, 3, figure=fig, hspace=0.35, wspace=0.3,
                           left=0.06, right=0.97, top=0.90, bottom=0.06)

    title_color = "#e0e0e0"
    text_color = "#cccccc"
    accent = "#4A90D9"

    fig.suptitle("OMNI-FT  —  Training Data Overview",
                 fontsize=24, fontweight="bold", color="white", y=0.96)

    # ── Panel 1: Horizontal bar chart (action types) ──────────────────────
    ax1 = fig.add_subplot(gs[:, 0])
    ax1.set_facecolor("#16213e")

    sorted_actions = sorted(stats["action_counts"].items(), key=lambda x: x[1])
    actions = [a for a, _ in sorted_actions]
    counts = [c for _, c in sorted_actions]
    colors = [CATEGORY_COLORS.get(ACTION_TO_CATEGORY.get(a, "Other"), "#666") for a in actions]

    bars = ax1.barh(range(len(actions)), counts, color=colors, edgecolor="none", height=0.7)
    ax1.set_yticks(range(len(actions)))
    ax1.set_yticklabels(actions, fontsize=9, color=text_color, fontfamily="monospace")
    ax1.set_xlabel("Count", color=text_color, fontsize=11)
    ax1.set_title("Actions Trained", fontsize=14, fontweight="bold",
                  color=title_color, pad=12)
    ax1.tick_params(colors=text_color)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.spines["bottom"].set_color("#333")
    ax1.spines["left"].set_color("#333")

    for bar, count in zip(bars, counts):
        ax1.text(bar.get_width() + 2, bar.get_y() + bar.get_height() / 2,
                 str(count), va="center", color=text_color, fontsize=8)

    # ── Panel 2: Donut chart (categories) ─────────────────────────────────
    ax2 = fig.add_subplot(gs[0, 1])
    ax2.set_facecolor("#1a1a2e")

    cat_order = ["System", "Browser", "Accessibility", "Vision", "Memory", "Completion"]
    cat_vals = [stats["category_counts"].get(c, 0) for c in cat_order]
    cat_colors = [CATEGORY_COLORS[c] for c in cat_order]

    wedges, texts, autotexts = ax2.pie(
        cat_vals, labels=cat_order, colors=cat_colors, autopct="%1.0f%%",
        startangle=90, pctdistance=0.78, wedgeprops=dict(width=0.45, edgecolor="#1a1a2e", linewidth=2),
        textprops=dict(color=text_color, fontsize=10),
    )
    for t in autotexts:
        t.set_fontsize(9)
        t.set_color("white")
        t.set_fontweight("bold")

    ax2.set_title("Category Breakdown", fontsize=14, fontweight="bold",
                  color=title_color, pad=12)
    centre = plt.Circle((0, 0), 0.35, fc="#1a1a2e")
    ax2.add_artist(centre)
    ax2.text(0, 0, f"{sum(cat_vals)}\nactions", ha="center", va="center",
             fontsize=13, fontweight="bold", color="white")

    # ── Panel 3: Stats cards ──────────────────────────────────────────────
    ax3 = fig.add_subplot(gs[0, 2])
    ax3.set_facecolor("#1a1a2e")
    ax3.axis("off")
    ax3.set_title("Dataset Stats", fontsize=14, fontweight="bold",
                  color=title_color, pad=12)

    stats_items = [
        ("Total Examples", str(stats["total"]), accent),
        ("Train / Val", f"{stats['train_count']} / {stats['val_count']}", "#E8A838"),
        ("Multi-turn", f"{stats['multi_turn']} ({stats['multi_turn']*100//max(stats['total'],1)}%)", "#50C878"),
        ("Single-turn", f"{stats['single_turn']} ({stats['single_turn']*100//max(stats['total'],1)}%)", "#9B59B6"),
        ("Action Types", str(stats["num_action_types"]), "#E85D75"),
        ("Model", "Ministral 8B + QLoRA", "#4A90D9"),
    ]

    for i, (label, value, color) in enumerate(stats_items):
        y = 0.88 - i * 0.155
        # Card background
        ax3.add_patch(plt.Rectangle((0.05, y - 0.05), 0.9, 0.12,
                      facecolor="#16213e", edgecolor="#333", linewidth=1,
                      transform=ax3.transAxes, zorder=1))
        ax3.text(0.12, y + 0.02, label, transform=ax3.transAxes,
                 fontsize=11, color="#888", va="center", zorder=2)
        ax3.text(0.88, y + 0.02, value, transform=ax3.transAxes,
                 fontsize=13, fontweight="bold", color=color, ha="right",
                 va="center", zorder=2)

    # ── Panel 4: Example commands per category ────────────────────────────
    ax4 = fig.add_subplot(gs[1, 1:])
    ax4.set_facecolor("#16213e")
    ax4.axis("off")
    ax4.set_title("What We Trained It To Do  —  Example Voice Commands",
                  fontsize=14, fontweight="bold", color=title_color, pad=12)

    showcase = {
        "System": [
            ('"Search YouTube for jazz"', "system_open_url"),
            ('"Open Slack"', "system_open"),
            ('"Cmd+S to save"', "system_key"),
        ],
        "Browser": [
            ('"Go to GitHub settings"', "browser_navigate"),
            ('"Click Submit"', "browser_click"),
            ('"Enter email in login"', "browser_fill"),
        ],
        "Accessibility": [
            ('"Click File menu"', "ax_click"),
            ('"Focus the search field"', "ax_focus"),
            ('"Read build output"', "ax_read"),
        ],
        "Memory & AI": [
            ('"Remember I like dark mode"', "memory_store"),
            ('"What\'s my manager\'s name?"', "memory_search"),
            ('"Draft a reply email"', "generate_text"),
        ],
    }

    col_x = [0.02, 0.26, 0.50, 0.74]
    for col_i, (cat, examples) in enumerate(showcase.items()):
        x = col_x[col_i]
        color = CATEGORY_COLORS.get(cat, CATEGORY_COLORS.get(cat.split(" ")[0], "#888"))
        ax4.text(x, 0.88, cat, transform=ax4.transAxes,
                 fontsize=13, fontweight="bold", color=color)
        for j, (cmd_text, action_text) in enumerate(examples):
            y = 0.66 - j * 0.26
            ax4.text(x, y, cmd_text, transform=ax4.transAxes,
                     fontsize=10, color="#ddd", style="italic")
            ax4.text(x, y - 0.11, f"→ {action_text}", transform=ax4.transAxes,
                     fontsize=9, color=color, fontfamily="monospace")

    if save_path:
        plt.savefig(save_path, dpi=180, facecolor=fig.get_facecolor())
        print(f"Saved to {save_path}")
    else:
        plt.show()


def main():
    parser = argparse.ArgumentParser(description="Training data visualization for presentation")
    parser.add_argument("--data-dir", default=str(Path(__file__).parent.parent / "data"))
    parser.add_argument("--save", default=None, help="Save to file (e.g. slides.png)")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    if not (data_dir / "train.jsonl").exists():
        print(f"train.jsonl not found in {data_dir}")
        return

    stats = analyze_data(data_dir)

    # Print summary
    print(f"\nDataset: {stats['total']} examples ({stats['train_count']} train, {stats['val_count']} val)")
    print(f"Multi-turn: {stats['multi_turn']}, Single-turn: {stats['single_turn']}")
    print(f"Action types: {stats['num_action_types']}")
    print()

    build_figure(stats, save_path=args.save)


if __name__ == "__main__":
    main()
