"""LoRA fine-tune for job-post -> JSON on a free T4 (fp16, not bf16).

python train.py --model Qwen/Qwen3-0.6B --data data --out outputs/lora

Key choices (explained in README):
* LoRA r=16, alpha=32 on all attention + MLP projections: small adapter (~10M params), enough for a format task.
* Loss only on the answer tokens (prompt tokens get label -100), so the model learns to *produce* JSON,
  not to reproduce the post.
* The prompt is built with the same function as predict.py, so train and inference inputs match exactly.
"""
import argparse
import json
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import torch
from peft import LoraConfig, get_peft_model
from transformers import (AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments)

from predict import prompt


def load_rows(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def encode(tok, row, max_len=512):
    p_ids = tok(prompt(tok, row["input"]), add_special_tokens=False)["input_ids"]
    a_ids = tok(json.dumps(row["output"], ensure_ascii=False) + tok.eos_token, add_special_tokens=False)["input_ids"]
    ids = (p_ids + a_ids)[:max_len]
    labels = ([-100] * len(p_ids) + a_ids)[:max_len]
    return {"input_ids": ids, "labels": labels}


def collate(batch, pad_id):
    n = max(len(b["input_ids"]) for b in batch)
    ids = torch.full((len(batch), n), pad_id)
    lab = torch.full((len(batch), n), -100)
    att = torch.zeros((len(batch), n), dtype=torch.long)
    for i, b in enumerate(batch):
        L = len(b["input_ids"])
        ids[i, :L] = torch.tensor(b["input_ids"])
        lab[i, :L] = torch.tensor(b["labels"])
        att[i, :L] = 1
    return {"input_ids": ids, "labels": lab, "attention_mask": att}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-0.6B")
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="outputs/lora")
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--lr", type=float, default=2e-4)
    a = ap.parse_args()

    tok = AutoTokenizer.from_pretrained(a.model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=torch.float16).cuda()
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                     target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    model = get_peft_model(model, cfg)  # adapters are kept in fp32 so fp16 AMP can unscale their grads
    model.print_trainable_parameters()

    train = [encode(tok, r) for r in load_rows(f"{a.data}/train.jsonl")]
    val = [encode(tok, r) for r in load_rows(f"{a.data}/val.jsonl")]
    args = TrainingArguments(
        output_dir=a.out, num_train_epochs=a.epochs, per_device_train_batch_size=8, per_device_eval_batch_size=8,
        gradient_accumulation_steps=2, learning_rate=a.lr, lr_scheduler_type="cosine", warmup_ratio=0.05,
        fp16=True, bf16=False, logging_steps=10, eval_strategy="steps", eval_steps=40, save_strategy="no",
        report_to="none", remove_unused_columns=False, seed=7)
    trainer = Trainer(model=model, args=args, train_dataset=train, eval_dataset=val,
                      data_collator=lambda b: collate(b, tok.pad_token_id))
    trainer.train()
    model.save_pretrained(a.out)
    tok.save_pretrained(a.out)

    hist = trainer.state.log_history
    json.dump(hist, open(f"{a.out}/log_history.json", "w"), indent=1)
    tr = [(h["step"], h["loss"]) for h in hist if "loss" in h]
    ev = [(h["step"], h["eval_loss"]) for h in hist if "eval_loss" in h]
    plt.figure(figsize=(6, 4))
    plt.plot(*zip(*tr), label="train loss")
    plt.plot(*zip(*ev), "o-", label="val loss")
    plt.xlabel("step"); plt.ylabel("loss"); plt.yscale("log"); plt.legend(); plt.title("LoRA fine-tune loss")
    plt.tight_layout(); plt.savefig(f"{a.out}/loss_curve.png", dpi=120)
    print("final val loss", ev[-1][1] if ev else math.nan)


if __name__ == "__main__":
    main()
