"""
OMNI-FT Model Evaluation & Comparison
Compares 3 models on 30 test commands:
  1. omni-ministral-8b-v2-fp16 — Fine-tuned (FP16) via HF Endpoint
  2. ministral-8b-base          — Base Ministral 8B Instruct via Mistral API
  3. mistral-large              — Mistral Large via Mistral API

Metrics: action_type accuracy, JSON validity, parameter quality, latency
Logs everything to W&B with bar charts and comparison tables.

Usage:
    pip install wandb mistralai requests
    python eval_compare.py
"""

import json
import os
import sys
import time
from pathlib import Path

import requests
import wandb
from mistralai import Mistral

# Import the canonical system prompt used during training
sys.path.insert(0, str(Path(__file__).parent.parent / "data"))
from generate_dataset import COMPACT_SYSTEM_PROMPT

# ──────────────────────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────────────────────
HF_API_KEY = os.environ.get("HF_API_KEY", "")
MISTRAL_API_KEY = os.environ.get("MISTRAL_API_KEY", "")
WANDB_API_KEY = os.environ.get("WANDB_API_KEY", "")
WANDB_PROJECT = "huggingface"

MODELS = {
    "omni-ministral-8b-v2-fp16": {
        "type": "hf",
        "url": "https://hov36unovur7odxi.eu-west-1.aws.endpoints.huggingface.cloud/v1/chat/completions",
        "model": "Kaiyang04/omni-ministral-8b-v2-fp16",
        "api_key": HF_API_KEY,
    },
    "ministral-8b-base": {
        "type": "mistral",
        "model": "ministral-8b-latest",
        "api_key": MISTRAL_API_KEY,
    },
    "mistral-large": {
        "type": "mistral",
        "model": "mistral-large-latest",
        "api_key": MISTRAL_API_KEY,
    },
}

TEMPERATURE = 0.1
MAX_TOKENS = 256
REQUEST_TIMEOUT_S = 60

# ──────────────────────────────────────────────────────────────
# 30 TEST CASES
# 10 simple | 10 medium | 5 memory | 5 ambiguous/natural speech
# ──────────────────────────────────────────────────────────────
TEST_CASES = [
    # ── SIMPLE (10): one-shot open/type/key/url ──────────────
    {
        "command": "open the Terminal app",
        "active_app": "Finder",
        "screen_elements": ["Dock: Finder, Safari, Terminal, Notes"],
        "expected_action": "system_open",
        "expected_key_param": "Terminal",
        "category": "simple",
    },
    {
        "command": "launch Slack",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons", "Dock: Finder, Safari, Slack"],
        "expected_action": "system_open",
        "expected_key_param": "Slack",
        "category": "simple",
    },
    {
        "command": "open Preview",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons", "Dock visible"],
        "expected_action": "system_open",
        "expected_key_param": "Preview",
        "category": "simple",
    },
    {
        "command": "type out hello world",
        "active_app": "TextEdit",
        "screen_elements": ["Empty document with cursor blinking"],
        "expected_action": "system_type",
        "expected_key_param": "hello world",
        "category": "simple",
    },
    {
        "command": "type my name is Kai",
        "active_app": "Notes",
        "screen_elements": ["Empty note with cursor"],
        "expected_action": "system_type",
        "expected_key_param": "Kai",
        "category": "simple",
    },
    {
        "command": "press command S to save",
        "active_app": "TextEdit",
        "screen_elements": ["Document with text content", "Menu: File, Edit, Format"],
        "expected_action": "system_key",
        "expected_key_param": "s",
        "category": "simple",
    },
    {
        "command": "press command Z to undo",
        "active_app": "TextEdit",
        "screen_elements": ["Document with text", "Menu: File, Edit, Format"],
        "expected_action": "system_key",
        "expected_key_param": "z",
        "category": "simple",
    },
    {
        "command": "open google.com",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons", "Dock visible"],
        "expected_action": "system_open_url",
        "expected_key_param": "google.com",
        "category": "simple",
    },
    {
        "command": "switch to Safari",
        "active_app": "TextEdit",
        "screen_elements": ["TextEdit window in foreground", "Dock: Safari icon visible"],
        "expected_action": "system_switch",
        "expected_key_param": "Safari",
        "category": "simple",
    },
    {
        "command": "go back to Finder",
        "active_app": "Safari",
        "browser_url": "https://www.google.com",
        "screen_elements": ["Safari window", "Dock: Finder icon"],
        "expected_action": "system_switch",
        "expected_key_param": "Finder",
        "category": "simple",
    },
    # ── MEDIUM (10): browser actions, search, multi-param ────
    {
        "command": "search Google for best pizza recipes",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons", "Dock: Finder, Safari"],
        "expected_action": "system_open_url",
        "expected_key_param": "pizza",
        "category": "medium",
    },
    {
        "command": "search YouTube for lo-fi hip hop beats",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons", "Dock visible"],
        "expected_action": "system_open_url",
        "expected_key_param": "lo-fi",
        "category": "medium",
    },
    {
        "command": "search Amazon for wireless headphones",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons", "Dock visible"],
        "expected_action": "system_open_url",
        "expected_key_param": "headphones",
        "category": "medium",
    },
    {
        "command": "go to youtube.com",
        "active_app": "Safari",
        "browser_url": "https://www.google.com",
        "screen_elements": ["Address bar: www.google.com", "Google search page"],
        "expected_action": "browser_navigate",
        "expected_key_param": "youtube",
        "category": "medium",
    },
    {
        "command": "navigate to github.com",
        "active_app": "Safari",
        "browser_url": "https://www.google.com",
        "screen_elements": ["Address bar: www.google.com", "Google search page"],
        "expected_action": "browser_navigate",
        "expected_key_param": "github",
        "category": "medium",
    },
    {
        "command": "click the Sign In button",
        "active_app": "Safari",
        "browser_url": "https://accounts.google.com",
        "screen_elements": [
            '{"tag":"button","text":"Sign In"}',
            '{"tag":"a","text":"Create account","href":"/signup"}',
        ],
        "expected_action": "browser_click",
        "expected_key_param": "Sign In",
        "category": "medium",
    },
    {
        "command": "type my email in the login field",
        "active_app": "Safari",
        "browser_url": "https://accounts.google.com/login",
        "screen_elements": [
            '{"tag":"input","type":"email","placeholder":"Email address","aria-label":"Email"}',
            '{"tag":"button","text":"Next"}',
        ],
        "expected_action": "browser_fill",
        "expected_key_param": "email",
        "category": "medium",
    },
    {
        "command": "open that Wikipedia link",
        "active_app": "Safari",
        "browser_url": "https://www.google.com/search?q=machine+learning",
        "screen_elements": [
            '{"tag":"a","text":"Machine learning - Wikipedia","href":"https://en.wikipedia.org/wiki/Machine_learning"}',
            '{"tag":"a","text":"ML Course - Stanford","href":"https://stanford.edu/ml"}',
        ],
        "expected_action": "browser_navigate",
        "expected_key_param": "wikipedia",
        "category": "medium",
    },
    {
        "command": "click the Submit button on this form",
        "active_app": "Safari",
        "browser_url": "https://forms.example.com/survey",
        "screen_elements": [
            '{"tag":"button","text":"Submit","type":"submit"}',
            '{"tag":"input","type":"text","placeholder":"Your answer"}',
        ],
        "expected_action": "browser_click",
        "expected_key_param": "Submit",
        "category": "medium",
    },
    {
        "command": "fill in the search box with machine learning",
        "active_app": "Safari",
        "browser_url": "https://scholar.google.com",
        "screen_elements": [
            '{"tag":"input","type":"text","aria-label":"Search","placeholder":"Search articles"}',
            '{"tag":"button","text":"Search"}',
        ],
        "expected_action": "browser_fill",
        "expected_key_param": "machine learning",
        "category": "medium",
    },
    # ── MEMORY (5): store and recall ─────────────────────────
    {
        "command": "remember that my favorite color is blue",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons"],
        "expected_action": "memory_store",
        "expected_key_param": "blue",
        "category": "memory",
    },
    {
        "command": "save that my meeting is at 3pm on Friday",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons"],
        "expected_action": "memory_store",
        "expected_key_param": "3pm",
        "category": "memory",
    },
    {
        "command": "remember I prefer dark mode in all apps",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons"],
        "expected_action": "memory_store",
        "expected_key_param": "dark mode",
        "category": "memory",
    },
    {
        "command": "what do you know about my preferences",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons"],
        "expected_action": "memory_search",
        "expected_key_param": "preferences",
        "category": "memory",
    },
    {
        "command": "do you remember what my favorite color is",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons"],
        "expected_action": "memory_search",
        "expected_key_param": "color",
        "category": "memory",
    },
    # ── AMBIGUOUS / NATURAL SPEECH (5): test robustness ──────
    {
        "command": "uhh can you like open Safari for me",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons", "Dock: Finder, Safari, Notes"],
        "expected_action": "system_open",
        "expected_key_param": "Safari",
        "category": "ambiguous",
    },
    {
        "command": "I need to write an email to my professor about the deadline",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons", "Dock visible"],
        "expected_action": "system_open",
        "expected_key_param": "Mail",
        "category": "ambiguous",
    },
    {
        "command": "what's on my screen right now",
        "active_app": "Safari",
        "browser_url": "https://news.example.com/ai-article",
        "screen_elements": ["Article: AI Advances in 2026", "Sidebar with related links"],
        "expected_action": "vision_analyze",
        "expected_key_param": "screen",
        "category": "ambiguous",
    },
    {
        "command": "I'm done, thanks",
        "active_app": "Safari",
        "browser_url": "https://www.youtube.com/watch?v=abc123",
        "screen_elements": ["YouTube video player", "Video title: Jazz Music Mix"],
        "expected_action": "done",
        "expected_key_param": "done",
        "category": "ambiguous",
    },
    {
        "command": "hmm show me some jazz music on youtube",
        "active_app": "Finder",
        "screen_elements": ["Desktop icons", "Dock visible"],
        "expected_action": "system_open_url",
        "expected_key_param": "jazz",
        "category": "ambiguous",
    },
]

# ──────────────────────────────────────────────────────────────
# PROMPT BUILDERS (match training data format)
# ──────────────────────────────────────────────────────────────

def build_user_content_merged(test: dict) -> str:
    """Build merged user message (system prompt + context) for fine-tuned models."""
    screen_elements_str = "\n".join(f"  {e}" for e in test["screen_elements"])
    browser_url = test.get("browser_url") or "none"
    return (
        f"{COMPACT_SYSTEM_PROMPT}\n\n"
        f"User command: '{test['command']}'\n"
        f"Active app: {test['active_app']}\n"
        f"Browser URL: {browser_url}\n"
        f"Screen elements:\n{screen_elements_str}"
    )


def build_user_content_split(test: dict) -> str:
    """Build user message (context only) for Mistral API models."""
    screen_elements_str = "\n".join(f"  {e}" for e in test["screen_elements"])
    browser_url = test.get("browser_url") or "none"
    return (
        f"User command: '{test['command']}'\n"
        f"Active app: {test['active_app']}\n"
        f"Browser URL: {browser_url}\n"
        f"Screen elements:\n{screen_elements_str}"
    )


# ──────────────────────────────────────────────────────────────
# MODEL CALLERS
# ──────────────────────────────────────────────────────────────

def call_hf_endpoint(test: dict, cfg: dict) -> dict:
    """Call fine-tuned model via HF Inference Endpoint (OpenAI-compatible)."""
    user_content = build_user_content_merged(test)
    try:
        resp = requests.post(
            cfg["url"],
            json={
                "model": cfg["model"],
                "messages": [{"role": "user", "content": user_content}],
                "max_tokens": MAX_TOKENS,
                "temperature": TEMPERATURE,
                "stream": False,
            },
            headers={
                "Authorization": f"Bearer {cfg['api_key']}",
                "Content-Type": "application/json",
            },
            timeout=REQUEST_TIMEOUT_S,
        )
        resp.raise_for_status()
        text = resp.json()["choices"][0]["message"]["content"]
        return parse_response(text)
    except Exception as e:
        print(f"  ERROR: {e}")
        return {"parsed": None, "raw": str(e), "valid_json": False}


def call_mistral_api(test: dict, cfg: dict) -> dict:
    """Call base Ministral or Mistral Large via Mistral API."""
    client = Mistral(api_key=cfg["api_key"])
    user_content = build_user_content_split(test)
    try:
        resp = client.chat.complete(
            model=cfg["model"],
            messages=[
                {"role": "system", "content": COMPACT_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
        )
        text = resp.choices[0].message.content
        return parse_response(text)
    except Exception as e:
        print(f"  ERROR: {e}")
        return {"parsed": None, "raw": str(e), "valid_json": False}


def parse_response(text: str) -> dict:
    """Extract JSON from model response, handling common artifacts."""
    cleaned = text

    # Strip [TOOL_CALLS] prefix (Mistral chat template artifact)
    tool_calls_idx = text.find("[TOOL_CALLS]")
    if tool_calls_idx != -1:
        cleaned = text[tool_calls_idx + len("[TOOL_CALLS]"):]

    # Try direct JSON parse
    stripped = cleaned.strip()
    try:
        return {"parsed": json.loads(stripped), "raw": text, "valid_json": True}
    except json.JSONDecodeError:
        pass

    # Strip markdown code fences
    if stripped.startswith("```"):
        lines = stripped.split("\n")
        lines = lines[1:]  # remove opening ```json
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
        try:
            return {"parsed": json.loads(stripped), "raw": text, "valid_json": True}
        except json.JSONDecodeError:
            pass

    # Try to find JSON object containing action_type
    for source in [cleaned, text]:
        at_idx = source.find('"action_type"')
        if at_idx == -1:
            continue
        brace_start = source.rfind("{", 0, at_idx)
        if brace_start == -1:
            continue
        depth = 0
        for i in range(brace_start, len(source)):
            if source[i] == "{":
                depth += 1
            elif source[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return {"parsed": json.loads(source[brace_start:i + 1]), "raw": text, "valid_json": True}
                    except json.JSONDecodeError:
                        break

    return {"parsed": None, "raw": text, "valid_json": False}


# ──────────────────────────────────────────────────────────────
# SCORING
# ──────────────────────────────────────────────────────────────

def score_response(result: dict, expected_action: str, expected_key_param: str) -> dict:
    """Score a model response on 4 dimensions."""
    scores = {
        "valid_json": result.get("valid_json", False),
        "correct_action": False,
        "has_parameters": False,
        "param_quality": False,
    }
    if result.get("parsed"):
        parsed = result["parsed"]
        action = parsed.get("action_type", "")
        scores["correct_action"] = action == expected_action
        scores["has_parameters"] = "parameters" in parsed and len(parsed.get("parameters", {})) > 0
        param_str = json.dumps(parsed.get("parameters", {})).lower()
        scores["param_quality"] = expected_key_param.lower() in param_str
    return scores


# ──────────────────────────────────────────────────────────────
# MAIN EVAL
# ──────────────────────────────────────────────────────────────

def main():
    print("=" * 70)
    print("OMNI-FT Model Comparison — 3 Models x 30 Commands")
    print("=" * 70)

    os.environ["WANDB_API_KEY"] = WANDB_API_KEY
    wandb.init(
        project=WANDB_PROJECT,
        name="3-model-comparison-30cases",
        config={
            "num_test_cases": len(TEST_CASES),
            "models": list(MODELS.keys()),
            "temperature": TEMPERATURE,
            "max_tokens": MAX_TOKENS,
        },
    )

    model_names = list(MODELS.keys())
    all_results = []

    for i, test in enumerate(TEST_CASES):
        print(f"\n--- Test {i+1}/{len(TEST_CASES)}: \"{test['command']}\" [{test['category']}] ---")
        print(f"    Expected: {test['expected_action']}")

        row = {
            "test_id": i + 1,
            "command": test["command"],
            "category": test["category"],
            "expected_action": test["expected_action"],
        }

        for model_name in model_names:
            cfg = MODELS[model_name]
            print(f"  [{model_name}] ", end="", flush=True)

            start = time.time()
            if cfg["type"] == "hf":
                result = call_hf_endpoint(test, cfg)
            else:
                result = call_mistral_api(test, cfg)
            elapsed = time.time() - start

            scores = score_response(result, test["expected_action"], test["expected_key_param"])

            actual_action = ""
            if result.get("parsed"):
                actual_action = result["parsed"].get("action_type", "N/A")

            status = "\u2713" if scores["correct_action"] else "\u2717"
            json_ok = "JSON\u2713" if scores["valid_json"] else "JSON\u2717"
            print(f"-> {actual_action} ({status}) {json_ok} [{elapsed:.1f}s]")

            row[f"{model_name}_action"] = actual_action
            row[f"{model_name}_correct"] = scores["correct_action"]
            row[f"{model_name}_valid_json"] = scores["valid_json"]
            row[f"{model_name}_has_params"] = scores["has_parameters"]
            row[f"{model_name}_param_quality"] = scores["param_quality"]
            row[f"{model_name}_latency"] = round(elapsed, 2)
            row[f"{model_name}_raw"] = result.get("raw", "")[:500]

        all_results.append(row)

    # ──────────────────────────────────────────────────────────
    # AGGREGATE SCORES
    # ──────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("RESULTS SUMMARY")
    print("=" * 70)

    total = len(TEST_CASES)
    summary = {}
    for model_name in model_names:
        correct = sum(1 for r in all_results if r.get(f"{model_name}_correct"))
        valid = sum(1 for r in all_results if r.get(f"{model_name}_valid_json"))
        params = sum(1 for r in all_results if r.get(f"{model_name}_param_quality"))
        avg_latency = sum(r.get(f"{model_name}_latency", 0) for r in all_results) / total

        summary[model_name] = {
            "action_accuracy": round(correct / total * 100, 1),
            "json_validity": round(valid / total * 100, 1),
            "param_quality": round(params / total * 100, 1),
            "avg_latency_s": round(avg_latency, 2),
            "correct_count": correct,
            "valid_count": valid,
            "param_count": params,
        }

        print(f"\n{model_name}:")
        print(f"  Action Accuracy:  {correct}/{total} ({correct/total*100:.0f}%)")
        print(f"  Valid JSON:       {valid}/{total} ({valid/total*100:.0f}%)")
        print(f"  Param Quality:    {params}/{total} ({params/total*100:.0f}%)")
        print(f"  Avg Latency:      {avg_latency:.2f}s")

    # Per-category breakdown
    categories = ["simple", "medium", "memory", "ambiguous"]
    print("\n" + "-" * 70)
    print("PER-CATEGORY BREAKDOWN")
    print("-" * 70)
    category_summary = {}
    for cat in categories:
        cat_tests = [r for r in all_results if r["category"] == cat]
        cat_total = len(cat_tests)
        category_summary[cat] = {}
        print(f"\n{cat.upper()} ({cat_total} tests):")
        for model_name in model_names:
            cat_correct = sum(1 for r in cat_tests if r.get(f"{model_name}_correct"))
            pct = cat_correct / cat_total * 100 if cat_total > 0 else 0
            category_summary[cat][model_name] = round(pct, 1)
            print(f"  {model_name}: {cat_correct}/{cat_total} ({pct:.0f}%)")

    # ──────────────────────────────────────────────────────────
    # W&B LOGGING
    # ──────────────────────────────────────────────────────────

    # 1. Flat summary metrics
    for model_name, metrics in summary.items():
        wandb.log({
            f"{model_name}/action_accuracy": metrics["action_accuracy"],
            f"{model_name}/json_validity": metrics["json_validity"],
            f"{model_name}/param_quality": metrics["param_quality"],
            f"{model_name}/avg_latency_s": metrics["avg_latency_s"],
        })

    # 2. Bar charts for each metric
    chart_configs = [
        ("action_accuracy", "Action Accuracy (%)", "Action Type Accuracy by Model"),
        ("json_validity", "Valid JSON (%)", "JSON Validity Rate by Model"),
        ("param_quality", "Parameter Quality (%)", "Parameter Quality by Model"),
        ("avg_latency_s", "Avg Latency (s)", "Average Latency by Model"),
    ]
    for metric_key, y_label, title in chart_configs:
        table = wandb.Table(
            data=[[m, s[metric_key]] for m, s in summary.items()],
            columns=["Model", y_label],
        )
        wandb.log({
            f"chart_{metric_key}": wandb.plot.bar(table, "Model", y_label, title=title),
        })

    # 3. Per-category accuracy bar charts
    for cat in categories:
        cat_data = [[m, category_summary[cat][m]] for m in model_names]
        cat_table = wandb.Table(data=cat_data, columns=["Model", "Accuracy (%)"])
        wandb.log({
            f"chart_category_{cat}": wandb.plot.bar(
                cat_table, "Model", "Accuracy (%)",
                title=f"Accuracy — {cat.title()} Commands",
            ),
        })

    # 4. Summary comparison table
    summary_table = wandb.Table(columns=[
        "Model", "Action Accuracy (%)", "JSON Validity (%)",
        "Param Quality (%)", "Avg Latency (s)",
    ])
    for model_name, metrics in summary.items():
        summary_table.add_data(
            model_name,
            metrics["action_accuracy"],
            metrics["json_validity"],
            metrics["param_quality"],
            metrics["avg_latency_s"],
        )
    wandb.log({"summary_table": summary_table})

    # 5. Full per-test results table
    detail_columns = ["#", "Command", "Category", "Expected"]
    for m in model_names:
        detail_columns += [f"{m} Action", f"{m} Correct", f"{m} JSON", f"{m} Params", f"{m} Latency"]
    detail_table = wandb.Table(columns=detail_columns)
    for r in all_results:
        row_data = [r["test_id"], r["command"], r["category"], r["expected_action"]]
        for m in model_names:
            row_data += [
                r.get(f"{m}_action", ""),
                r.get(f"{m}_correct", False),
                r.get(f"{m}_valid_json", False),
                r.get(f"{m}_param_quality", False),
                r.get(f"{m}_latency", 0),
            ]
        detail_table.add_data(*row_data)
    wandb.log({"detail_results": detail_table})

    # 6. Per-test accuracy heatmap
    heatmap_table = wandb.Table(columns=["Command"] + model_names)
    for r in all_results:
        heatmap_row = [r["command"]]
        for m in model_names:
            heatmap_row.append(1 if r.get(f"{m}_correct") else 0)
        heatmap_table.add_data(*heatmap_row)
    wandb.log({"accuracy_heatmap": heatmap_table})

    run_url = wandb.run.url
    wandb.finish()

    print(f"\n{'=' * 70}")
    print(f"Results logged to W&B: {run_url}")
    print(f"{'=' * 70}")

    # Save results locally
    output_path = Path(__file__).parent / "compare_results.json"
    with open(output_path, "w") as f:
        json.dump({"summary": summary, "category_summary": category_summary, "details": all_results}, f, indent=2, default=str)
    print(f"Local results saved to {output_path}")


if __name__ == "__main__":
    main()
