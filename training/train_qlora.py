"""QLoRA SFT starter. Expects reviewed conversational JSONL; does not fetch data."""
import argparse
from pathlib import Path

import torch

DEFAULT_MODEL = "saidutta69/Qwen3-4B-Thinking-heretic"
from datasets import load_dataset
from peft import LoraConfig, prepare_model_for_kbit_training
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from trl import SFTConfig, SFTTrainer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/training.yaml")
    parser.add_argument("--model", default=None)
    parser.add_argument("--revision", default=None, help="Immutable Hugging Face commit; taken from the config when omitted")
    parser.add_argument("--train", default="data/train.jsonl")
    parser.add_argument("--validation", default="data/validation.jsonl")
    parser.add_argument("--output", default="output/adapters/conflict-research-4b")
    parser.add_argument("--max-length", type=int, default=None)
    parser.add_argument("--epochs", type=float, default=None)
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--grad-accum", type=int, default=None)
    parser.add_argument("--learning-rate", type=float, default=None)
    parser.add_argument("--gradient-checkpointing", action="store_true", default=None)
    args = parser.parse_args()

    # The config is the source of truth for model and revision; flags override it.
    config: dict = {}
    for candidate in (Path(args.config), Path("configs/training.example.yaml")):
        if candidate.exists():
            import yaml

            config = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
            break
    model_cfg = config.get("model") or {}
    model_id = args.model or model_cfg.get("id") or DEFAULT_MODEL
    revision = args.revision or model_cfg.get("revision")
    data_cfg = config.get("data") or {}
    opt_cfg = config.get("optimization") or {}

    max_length = args.max_length or data_cfg.get("max_length") or 256
    epochs = args.epochs or opt_cfg.get("epochs") or 2
    batch_size = args.batch_size or opt_cfg.get("per_device_train_batch_size") or 16
    grad_accum = args.grad_accum or opt_cfg.get("gradient_accumulation_steps") or 1
    learning_rate = args.learning_rate or opt_cfg.get("learning_rate") or 1e-4
    warmup_steps = int(opt_cfg.get("warmup_steps") or 90)
    gradient_checkpointing = (
        args.gradient_checkpointing
        if args.gradient_checkpointing is not None
        else bool(opt_cfg.get("gradient_checkpointing", False))
    )
    if not revision:
        raise SystemExit(
            "No pinned revision. Set model.revision in the config or pass --revision; "
            "an unpinned model can change underneath the run."
        )

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this QLoRA configuration")
    for path in (args.train, args.validation):
        if not Path(path).is_file():
            raise FileNotFoundError(path)

    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    local_model = Path(model_id).is_dir()
    model_kwargs = {} if local_model else {"revision": revision}
    tokenizer = AutoTokenizer.from_pretrained(
        model_id, use_fast=True, **model_kwargs
    )
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=dtype,
    )
    model = AutoModelForCausalLM.from_pretrained(
        model_id,
        quantization_config=quant, device_map="auto", torch_dtype=dtype,
        use_kernels=False,
        **model_kwargs,
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(
        model, use_gradient_checkpointing=gradient_checkpointing
    )

    data = load_dataset(
        "json",
        data_files={"train": args.train, "validation": args.validation},
    )
    for split in data:
        if not all("messages" in row for row in data[split]):
            raise ValueError(f"{split} records must contain messages")

    peft_config = LoraConfig(
        r=16, lora_alpha=32, lora_dropout=0.05,
        target_modules="all-linear", bias="none", task_type="CAUSAL_LM",
    )
    train_config = SFTConfig(
        output_dir=args.output, num_train_epochs=epochs,
        per_device_train_batch_size=batch_size, per_device_eval_batch_size=batch_size,
        gradient_accumulation_steps=grad_accum, learning_rate=learning_rate,
        warmup_steps=warmup_steps, weight_decay=0.01, lr_scheduler_type="cosine",
        optim="paged_adamw_8bit", max_length=max_length, packing=False,
        assistant_only_loss=True, gradient_checkpointing=gradient_checkpointing,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        bf16=dtype == torch.bfloat16, fp16=dtype == torch.float16,
        eval_strategy="steps", eval_steps=200,
        save_strategy="steps", save_steps=200, save_total_limit=3,
        load_best_model_at_end=True, logging_steps=10, report_to="none", seed=42,
    )
    trainer = SFTTrainer(
        model=model, args=train_config,
        train_dataset=data["train"], eval_dataset=data["validation"],
        processing_class=tokenizer, peft_config=peft_config,
    )
    trainer.train()
    trainer.save_model(args.output)
    tokenizer.save_pretrained(args.output)
    print(f"Adapter saved to {args.output}")


if __name__ == "__main__":
    main()
