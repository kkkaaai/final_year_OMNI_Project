#!/usr/bin/env python3
"""
Augment training data with realistic messy speech patterns.

Takes the clean 400 examples and creates noisy versions that mimic
real Whisper transcriptions from voice input: filler words, casual
phrasing, false starts, hedging, lowercase, etc.

Doubles the dataset from 400 -> 800 examples.
"""

import json
import random
import re
from pathlib import Path

random.seed(42)

# ---------------------------------------------------------------------------
# Speech noise transformations
# ---------------------------------------------------------------------------

FILLER_PREFIXES = [
    "uh ", "um ", "hey ", "hey can you ", "yo ", "so ", "ok ",
    "ok so ", "hey uh ", "can you ", "can you like ",
    "yeah ", "yeah can you ", "so like ", "alright ",
]

FILLER_INSERTS = [
    " like ", " uh ", " um ", " you know ", " basically ",
    " kind of ", " sort of ",
]

HEDGING_SUFFIXES = [
    " or whatever", " or something", " I guess", " I think",
    " please", " real quick", " for me", " if you can",
    " yeah", " thanks",
]

CASUAL_REPLACEMENTS = [
    ("open", "pull up"),
    ("open", "bring up"),
    ("open", "fire up"),
    ("search for", "look up"),
    ("search for", "find me"),
    ("search", "look up"),
    ("navigate to", "go to"),
    ("click on", "hit"),
    ("click", "tap"),
    ("launch", "open up"),
    ("launch", "start up"),
    ("type", "put in"),
    ("type", "write"),
    ("press", "hit"),
    ("switch to", "go to"),
    ("switch to", "jump to"),
    ("compose", "write"),
    ("remember that", "oh yeah"),
    ("what is", "what's"),
    ("what are", "what're"),
    ("do not", "don't"),
    ("can not", "can't"),
    ("I will", "I'll"),
    ("I am", "I'm"),
    ("it is", "it's"),
]


def add_filler_prefix(cmd: str) -> str:
    """Prepend a casual filler phrase."""
    prefix = random.choice(FILLER_PREFIXES)
    return prefix + cmd[0].lower() + cmd[1:]


def insert_filler_word(cmd: str) -> str:
    """Insert a filler word at a random word boundary."""
    words = cmd.split()
    if len(words) < 3:
        return cmd
    pos = random.randint(1, len(words) - 1)
    filler = random.choice(FILLER_INSERTS).strip()
    words.insert(pos, filler)
    return " ".join(words)


def add_hedge_suffix(cmd: str) -> str:
    """Append hedging language."""
    cmd = cmd.rstrip(".")
    return cmd + random.choice(HEDGING_SUFFIXES)


def casual_rephrase(cmd: str) -> str:
    """Replace a formal phrase with a casual one."""
    candidates = [(old, new) for old, new in CASUAL_REPLACEMENTS
                  if old.lower() in cmd.lower()]
    if not candidates:
        return cmd
    old, new = random.choice(candidates)
    return re.sub(re.escape(old), new, cmd, count=1, flags=re.IGNORECASE)


def lowercase_and_strip_punct(cmd: str) -> str:
    """Lowercase and optionally drop trailing punctuation."""
    cmd = cmd.lower()
    cmd = cmd.rstrip(".!?")
    return cmd


def add_false_start(cmd: str) -> str:
    """Add a false start or self-correction."""
    words = cmd.split()
    if len(words) < 3:
        return cmd
    starters = [
        f"{words[0]}... no wait, ",
        f"{words[0]} {words[1]}... actually ",
        "wait, ",
        "actually, ",
        "no, ",
    ]
    return random.choice(starters) + cmd


def make_messy(cmd: str) -> str:
    """Apply 2-4 random transformations to make a clean command messy."""
    transforms = [
        (0.7, lowercase_and_strip_punct),
        (0.5, add_filler_prefix),
        (0.4, insert_filler_word),
        (0.4, add_hedge_suffix),
        (0.3, casual_rephrase),
        (0.15, add_false_start),
    ]

    result = cmd
    applied = 0
    for prob, fn in transforms:
        if random.random() < prob and applied < 4:
            result = fn(result)
            applied += 1

    # Ensure at least one transform was applied
    if applied == 0:
        result = lowercase_and_strip_punct(result)
        result = add_filler_prefix(result)

    # Clean up double spaces
    result = re.sub(r"  +", " ", result).strip()
    return result


# ---------------------------------------------------------------------------
# Augmentation pipeline
# ---------------------------------------------------------------------------

def extract_user_command(user_content: str) -> tuple[str, str, str]:
    """Extract the user command from the user message content.

    Returns (before_cmd, command, after_cmd) so we can replace just the command.
    """
    match = re.search(r"User command: '(.+?)'\n", user_content)
    if not match:
        return "", "", user_content
    cmd = match.group(1)
    start = match.start()
    end = match.end()
    return user_content[:start], cmd, user_content[end:]


def augment_example(example: dict) -> dict | None:
    """Create a messy-speech version of a training example."""
    user_msg = example["messages"][0]["content"]
    before, cmd, after = extract_user_command(user_msg)

    if not cmd:
        return None

    messy_cmd = make_messy(cmd)

    # Skip if the messy version is identical
    if messy_cmd == cmd:
        return None

    new_user_msg = before + f"User command: '{messy_cmd}'\n" + after

    return {
        "messages": [
            {"role": "user", "content": new_user_msg},
            {"role": "assistant", "content": example["messages"][1]["content"]},
        ]
    }


def augment_file(input_path: Path, output_path: Path) -> tuple[int, int]:
    """Augment a JSONL file: original + messy duplicates."""
    originals = []
    with open(input_path) as f:
        for line in f:
            originals.append(json.loads(line))

    augmented = []
    for ex in originals:
        noisy = augment_example(ex)
        if noisy:
            augmented.append(noisy)

    # Combine: all originals + all augmented, then shuffle
    combined = originals + augmented
    random.shuffle(combined)

    with open(output_path, "w") as f:
        for ex in combined:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")

    return len(originals), len(augmented)


def main():
    data_dir = Path(__file__).parent / "data"

    print("Speech Augmentation Pass")
    print("=" * 50)

    for split in ["train", "val"]:
        input_path = data_dir / f"{split}.jsonl"
        output_path = data_dir / f"{split}.jsonl"  # overwrite in place

        orig_count, aug_count = augment_file(input_path, output_path)
        total = orig_count + aug_count
        print(f"  {split}: {orig_count} original + {aug_count} augmented = {total} total")

    # Show some examples of the augmentation
    print(f"\n{'=' * 50}")
    print("Sample augmentations (clean -> messy):")
    print("=" * 50)

    samples = [
        "Open Safari",
        "Search YouTube for steak recipes",
        "Click the Submit button",
        "Type my email kai@gmail.com",
        "Switch to Slack",
        "What's my favorite restaurant",
        "Write an email to my professor saying I'll be late",
        "Press Enter",
    ]
    for cmd in samples:
        messy = make_messy(cmd)
        print(f"  {cmd:55s} -> {messy}")

    # Final counts
    train_count = sum(1 for _ in open(data_dir / "train.jsonl"))
    val_count = sum(1 for _ in open(data_dir / "val.jsonl"))
    print(f"\nFinal dataset: {train_count} train + {val_count} val = {train_count + val_count} total")


if __name__ == "__main__":
    main()
