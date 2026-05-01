#!/usr/bin/env python3
"""
Fine-tune Ministral 8B on OMNI action planning data.

Uses Unsloth + QLoRA for efficient 4-bit fine-tuning on a single GPU.
Designed to run on Google Colab with a T4 GPU.

Training config (continued fine-tuning):
    - Base model: Kaiyang04/omni-ministral-8b-fp16 (existing fine-tuned model)
    - Method: QLoRA (4-bit quantization, LoRA rank 16)
    - Data: ~737 train / ~183 val examples (single-turn + multi-turn)
    - 2 epochs, batch size 8 (2 x 4 gradient accumulation), lr 1e-4
    - W&B tracking enabled

Usage (Colab):
    !pip install unsloth
    !python finetune.py

Usage (local with GPU):
    python finetune.py --local
"""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default=str(Path(__file__).parent.parent / "data"))
    parser.add_argument("--output-dir", default="./omnift-ministral-8b")
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--grad-accum", type=int, default=4)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--lora-rank", type=int, default=16)
    parser.add_argument("--max-seq-length", type=int, default=2048)
    parser.add_argument("--push-to-hub", action="store_true")
    parser.add_argument("--hub-model-id", default="omnift-ministral-8b")
    args = parser.parse_args()

    print("Loading Unsloth + model...")
    from unsloth import FastLanguageModel

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name="Kaiyang04/omni-ministral-8b-fp16",
        max_seq_length=args.max_seq_length,
        dtype=None,  # Auto-detect
        load_in_4bit=True,
    )

    # Add LoRA adapters
    model = FastLanguageModel.get_peft_model(
        model,
        r=args.lora_rank,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                         "gate_proj", "up_proj", "down_proj"],
        lora_alpha=args.lora_rank,
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
    )

    # Load dataset
    print("Loading dataset...")
    from datasets import Dataset

    def load_jsonl(path):
        examples = []
        with open(path) as f:
            for line in f:
                examples.append(json.loads(line))
        return examples

    train_data = load_jsonl(Path(args.data_dir) / "train.jsonl")
    val_data = load_jsonl(Path(args.data_dir) / "val.jsonl")

    # Convert to chat format for the tokenizer
    def format_example(example):
        messages = example["messages"]
        text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
        return {"text": text}

    train_dataset = Dataset.from_list(train_data).map(format_example)
    val_dataset = Dataset.from_list(val_data).map(format_example)

    print(f"Train: {len(train_dataset)} examples")
    print(f"Val: {len(val_dataset)} examples")

    # Training
    from trl import SFTTrainer
    from transformers import TrainingArguments

    total_steps = (len(train_dataset) // (args.batch_size * args.grad_accum)) * args.epochs
    print(f"Total training steps: {total_steps}")

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=train_dataset,
        eval_dataset=val_dataset,
        dataset_text_field="text",
        max_seq_length=args.max_seq_length,
        args=TrainingArguments(
            output_dir=args.output_dir,
            per_device_train_batch_size=args.batch_size,
            gradient_accumulation_steps=args.grad_accum,
            num_train_epochs=args.epochs,
            learning_rate=args.lr,
            fp16=True,
            logging_steps=10,
            eval_strategy="steps",
            eval_steps=50,
            save_strategy="steps",
            save_steps=100,
            warmup_steps=20,
            weight_decay=0.01,
            lr_scheduler_type="cosine",
            report_to="wandb",
            run_name="omni-ministral-8b-multiturn-continued",
        ),
    )

    print("Starting training...")
    trainer.train()

    print("Saving model...")
    trainer.save_model(args.output_dir)

    if args.push_to_hub:
        print(f"Pushing to HuggingFace Hub: {args.hub_model_id}")
        model.push_to_hub(args.hub_model_id)
        tokenizer.push_to_hub(args.hub_model_id)

    print("Done!")


if __name__ == "__main__":
    main()
