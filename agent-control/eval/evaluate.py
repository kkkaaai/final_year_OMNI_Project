#!/usr/bin/env python3
"""
Evaluate the fine-tuned Ministral 8B model on sample commands.

Sends test commands to the HuggingFace Inference Endpoint and compares
the model's predicted action_type + parameters against expected outputs.

Usage:
    python evaluate.py --endpoint URL --api-key KEY
    python evaluate.py --endpoint URL --api-key KEY --wandb  # Log to W&B
"""

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

# Add parent dir to path for importing the system prompt
sys.path.insert(0, str(Path(__file__).parent.parent / "data"))
from generate_dataset import COMPACT_SYSTEM_PROMPT

# ---------------------------------------------------------------------------
# Test cases: (command, active_app, screen_context, expected_action_type, key_params)
# ---------------------------------------------------------------------------

TEST_CASES = [
    {
        "name": "open_safari",
        "command": "Open Safari",
        "active_app": "Finder",
        "screen_context": None,
        "expected_action": "system_open",
        "expected_params": {"app_name": "Safari"},
    },
    {
        "name": "search_youtube",
        "command": "Search YouTube for jazz music",
        "active_app": "Finder",
        "screen_context": None,
        "expected_action": "system_open_url",
        "expected_params_contains": {"url": "youtube.com"},
    },
    {
        "name": "click_link_in_browser",
        "command": "Click the first video",
        "active_app": "Safari",
        "screen_context": 'Browser URL: https://www.youtube.com/results?search_query=jazz\n[{"tag":"a","text":"Jazz Music - Best of Jazz","href":"/watch?v=abc123"},{"tag":"a","text":"Smooth Jazz","href":"/watch?v=def456"}]',
        "expected_action": "browser_navigate",
        "expected_params_contains": {"url": "/watch"},
    },
    {
        "name": "remember_preference",
        "command": "Remember I like jazz music",
        "active_app": "Safari",
        "screen_context": None,
        "expected_action": "memory_store",
        "expected_params_contains": {"content": "jazz"},
    },
    {
        "name": "recall_memory",
        "command": "What music do I like?",
        "active_app": "Finder",
        "screen_context": None,
        "expected_action": "memory_search",
        "expected_params_contains": {"query": "music"},
    },
    {
        "name": "open_gmail",
        "command": "Open my email",
        "active_app": "Finder",
        "screen_context": None,
        "expected_action": "system_open_url",
        "expected_params_contains": {"url": "mail"},
    },
    {
        "name": "type_text",
        "command": "Type hello world",
        "active_app": "TextEdit",
        "screen_context": None,
        "expected_action": "system_type",
        "expected_params_contains": {"text": "hello world"},
    },
    {
        "name": "save_file",
        "command": "Save this file",
        "active_app": "TextEdit",
        "screen_context": None,
        "expected_action": "system_key",
        "expected_params": {"key": "s", "modifiers": ["command"]},
    },
    {
        "name": "switch_app",
        "command": "Switch to Terminal",
        "active_app": "Safari",
        "screen_context": None,
        "expected_action": "system_switch",
        "expected_params_contains": {"app_name": "Terminal"},
    },
    {
        "name": "navigate_in_browser",
        "command": "Go to google.com",
        "active_app": "Safari",
        "screen_context": "Browser URL: https://www.apple.com",
        "expected_action": "browser_navigate",
        "expected_params_contains": {"url": "google.com"},
    },
    {
        "name": "volume_search",
        "command": "Search Google for best headphones 2026",
        "active_app": "Finder",
        "screen_context": None,
        "expected_action": "system_open_url",
        "expected_params_contains": {"url": "google.com"},
    },
    {
        "name": "open_app_terminal",
        "command": "Launch the terminal",
        "active_app": "Finder",
        "screen_context": None,
        "expected_action": "system_open",
        "expected_params_contains": {"app_name": "Terminal"},
    },
]


def call_model(endpoint: str, api_key: str, command: str, active_app: str, screen_context: str | None) -> dict:
    """Call the fine-tuned model and return parsed JSON."""
    user_content = f"<user_voice_command>{command}</user_voice_command>\n\n"
    user_content += f"<active_app>{active_app}</active_app>\n\n"
    if screen_context:
        user_content += f"<screen_context>{screen_context}</screen_context>\n\n"
    user_content += "Execute this command."

    payload = {
        "model": "tgi",
        "messages": [
            {"role": "system", "content": COMPACT_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        "max_tokens": 512,
        "temperature": 0.1,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    response = httpx.post(endpoint, json=payload, headers=headers, timeout=60.0)
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]

    # Parse JSON from response
    content = content.strip()
    if content.startswith("```"):
        lines = content.split("\n")
        content = "\n".join(lines[1:-1])
    brace_start = content.find("{")
    if brace_start > 0:
        content = content[brace_start:]

    return json.loads(content)


def check_result(test: dict, result: dict) -> tuple[bool, str]:
    """Check if model output matches expected. Returns (passed, detail)."""
    action = result.get("action_type", "")
    params = result.get("parameters", {})

    # Check action type
    if action != test["expected_action"]:
        return False, f"action={action}, expected={test['expected_action']}"

    # Check exact params
    if "expected_params" in test:
        for key, val in test["expected_params"].items():
            actual = params.get(key)
            if isinstance(val, list):
                if sorted(actual or []) != sorted(val):
                    return False, f"param {key}={actual}, expected={val}"
            elif actual != val:
                return False, f"param {key}={actual}, expected={val}"

    # Check params contain substring
    if "expected_params_contains" in test:
        for key, substring in test["expected_params_contains"].items():
            actual = str(params.get(key, "")).lower()
            if substring.lower() not in actual:
                return False, f"param {key}='{params.get(key)}' missing '{substring}'"

    return True, "OK"


def main():
    parser = argparse.ArgumentParser(description="Evaluate fine-tuned OMNI model")
    parser.add_argument("--endpoint", required=True, help="HF Inference Endpoint URL")
    parser.add_argument("--api-key", required=True, help="HF API key")
    parser.add_argument("--wandb", action="store_true", help="Log results to W&B")
    parser.add_argument("--wandb-project", default="omni-ft-eval", help="W&B project name")
    args = parser.parse_args()

    results = []
    passed = 0
    failed = 0
    errors = 0

    print(f"\nEvaluating {len(TEST_CASES)} test cases against {args.endpoint}\n")
    print(f"{'Test':<30} {'Result':<10} {'Detail'}")
    print("-" * 80)

    for test in TEST_CASES:
        try:
            start = time.time()
            output = call_model(
                args.endpoint, args.api_key,
                test["command"], test["active_app"], test.get("screen_context"),
            )
            latency = time.time() - start

            ok, detail = check_result(test, output)
            status = "PASS" if ok else "FAIL"
            if ok:
                passed += 1
            else:
                failed += 1

            results.append({
                "name": test["name"],
                "command": test["command"],
                "expected_action": test["expected_action"],
                "predicted_action": output.get("action_type"),
                "thought": output.get("thought", "")[:100],
                "passed": ok,
                "detail": detail,
                "latency_ms": round(latency * 1000),
            })

            print(f"{test['name']:<30} {status:<10} {detail}")

        except Exception as e:
            errors += 1
            results.append({
                "name": test["name"],
                "command": test["command"],
                "passed": False,
                "detail": f"ERROR: {e}",
                "latency_ms": 0,
            })
            print(f"{test['name']:<30} {'ERROR':<10} {e}")

    # Summary
    total = len(TEST_CASES)
    print(f"\n{'=' * 80}")
    print(f"Results: {passed}/{total} passed, {failed} failed, {errors} errors")
    print(f"Accuracy: {passed/total*100:.1f}%")

    avg_latency = sum(r.get("latency_ms", 0) for r in results) / max(len(results), 1)
    print(f"Avg latency: {avg_latency:.0f}ms")

    # W&B logging
    if args.wandb:
        try:
            import wandb
            wandb.init(project=args.wandb_project, name=f"eval-{int(time.time())}")
            wandb.log({
                "accuracy": passed / total,
                "passed": passed,
                "failed": failed,
                "errors": errors,
                "total": total,
                "avg_latency_ms": avg_latency,
            })

            # Log per-test results as a table
            table = wandb.Table(columns=["name", "command", "expected", "predicted", "passed", "latency_ms"])
            for r in results:
                table.add_data(
                    r["name"], r["command"],
                    r.get("expected_action", ""), r.get("predicted_action", ""),
                    r.get("passed", False), r.get("latency_ms", 0),
                )
            wandb.log({"eval_results": table})
            wandb.finish()
            print("\nResults logged to W&B")
        except ImportError:
            print("\nW&B not installed. Run: pip install wandb")

    # Save results to JSON
    output_path = Path(__file__).parent / "eval_results.json"
    with open(output_path, "w") as f:
        json.dump({
            "accuracy": passed / total,
            "total": total,
            "passed": passed,
            "failed": failed,
            "results": results,
        }, f, indent=2)
    print(f"Results saved to {output_path}")


if __name__ == "__main__":
    main()
