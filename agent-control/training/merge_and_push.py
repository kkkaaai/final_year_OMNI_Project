#!/usr/bin/env python3
"""
Merge LoRA adapter into base model and push to HuggingFace Hub.

After training on Colab, this script:
1. Loads the base model + LoRA adapter
2. Merges them into a single model
3. Pushes to HuggingFace Hub for deployment as an Inference Endpoint

Usage:
    python merge_and_push.py --adapter-path ./omnift-ministral-8b --hub-id your-username/omnift-ministral-8b
"""

import argparse


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--adapter-path", required=True, help="Path to LoRA adapter checkpoint")
    parser.add_argument("--hub-id", required=True, help="HuggingFace Hub model ID (e.g., username/model-name)")
    parser.add_argument("--max-seq-length", type=int, default=2048)
    args = parser.parse_args()

    print("Loading model + adapter...")
    from unsloth import FastLanguageModel

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.adapter_path,
        max_seq_length=args.max_seq_length,
        dtype=None,
        load_in_4bit=True,
    )

    print(f"Merging and pushing to {args.hub_id}...")
    model.push_to_hub_merged(
        args.hub_id,
        tokenizer,
        save_method="merged_16bit",
    )

    print(f"Model pushed to https://huggingface.co/{args.hub_id}")
    print("\nNext steps:")
    print(f"  1. Go to https://huggingface.co/{args.hub_id}")
    print("  2. Click 'Deploy' > 'Inference Endpoints'")
    print("  3. Select GPU (T4 recommended)")
    print("  4. Copy the endpoint URL to your .env file")


if __name__ == "__main__":
    main()
