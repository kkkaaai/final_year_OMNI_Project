#!/usr/bin/env python3
"""
Visualize the training data distribution across action types.

Generates a bar chart showing how many examples per action type exist
in the training dataset. Useful for showing judges the data coverage.

Usage:
    python visualize.py                    # Show plot
    python visualize.py --save chart.png   # Save to file
"""

import argparse
import json
from collections import Counter
from pathlib import Path


def load_action_distribution(jsonl_path: Path) -> Counter:
    """Load JSONL and count action types."""
    counts = Counter()
    with open(jsonl_path) as f:
        for line in f:
            example = json.loads(line)
            messages = example.get("messages", [])
            for msg in messages:
                if msg.get("role") == "assistant":
                    try:
                        content = json.loads(msg["content"])
                        action = content.get("action_type", "unknown")
                        counts[action] += 1
                    except (json.JSONDecodeError, KeyError):
                        counts["parse_error"] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description="Visualize training data distribution")
    parser.add_argument("--data-dir", default=str(Path(__file__).parent.parent / "data"),
                        help="Directory containing train.jsonl and val.jsonl")
    parser.add_argument("--save", help="Save chart to file instead of showing")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    train_path = data_dir / "train.jsonl"
    val_path = data_dir / "val.jsonl"

    if not train_path.exists():
        print(f"Training data not found at {train_path}")
        return

    # Count action types
    train_counts = load_action_distribution(train_path)
    val_counts = load_action_distribution(val_path) if val_path.exists() else Counter()
    total_counts = train_counts + val_counts

    # Print text summary
    print(f"\n{'Action Type':<25} {'Train':>8} {'Val':>8} {'Total':>8}")
    print("-" * 55)
    for action, count in sorted(total_counts.items(), key=lambda x: -x[1]):
        t = train_counts.get(action, 0)
        v = val_counts.get(action, 0)
        print(f"{action:<25} {t:>8} {v:>8} {count:>8}")
    print("-" * 55)
    print(f"{'TOTAL':<25} {sum(train_counts.values()):>8} {sum(val_counts.values()):>8} {sum(total_counts.values()):>8}")

    # Try to create matplotlib chart
    try:
        import matplotlib
        matplotlib.use("Agg" if args.save else "TkAgg")
        import matplotlib.pyplot as plt

        sorted_actions = sorted(total_counts.items(), key=lambda x: -x[1])
        actions = [a for a, _ in sorted_actions]
        train_vals = [train_counts.get(a, 0) for a in actions]
        val_vals = [val_counts.get(a, 0) for a in actions]

        fig, ax = plt.subplots(figsize=(14, 7))

        x = range(len(actions))
        width = 0.35
        ax.bar([i - width/2 for i in x], train_vals, width, label="Train", color="#4A90D9")
        ax.bar([i + width/2 for i in x], val_vals, width, label="Val", color="#E8A838")

        ax.set_xlabel("Action Type", fontsize=12)
        ax.set_ylabel("Count", fontsize=12)
        ax.set_title("OMNI-FT Training Data Distribution (795 examples, 21 action types)", fontsize=14)
        ax.set_xticks(x)
        ax.set_xticklabels(actions, rotation=45, ha="right", fontsize=9)
        ax.legend()
        ax.grid(axis="y", alpha=0.3)

        plt.tight_layout()

        if args.save:
            plt.savefig(args.save, dpi=150)
            print(f"\nChart saved to {args.save}")
        else:
            plt.show()

    except ImportError:
        print("\nInstall matplotlib for chart visualization: pip install matplotlib")


if __name__ == "__main__":
    main()
