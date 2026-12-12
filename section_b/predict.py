"""python predict.py --model-dir <folder or HF repo> --input test.jsonl --output preds.jsonl [--gold-metrics m.json]

--model-dir may be a full model OR a LoRA adapter (detected via adapter_config.json).
Greedy decoding, batched, left padding.  Output rows keep the input order.
"""
import argparse
import json

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from common import build_messages, parse_output, score


def load(model_dir):
    dtype = torch.float16 if torch.cuda.is_available() else torch.float32
    try:
        from peft import AutoPeftModelForCausalLM, PeftConfig
        PeftConfig.from_pretrained(model_dir)  # raises if it is not an adapter
        model = AutoPeftModelForCausalLM.from_pretrained(model_dir, torch_dtype=dtype)
        model = model.merge_and_unload()
    except Exception:
        model = AutoModelForCausalLM.from_pretrained(model_dir, torch_dtype=dtype)
    tok = AutoTokenizer.from_pretrained(model_dir)
    tok.padding_side = "left"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    return model.to("cuda" if torch.cuda.is_available() else "cpu").eval(), tok


def prompt(tok, post):
    kw = {"enable_thinking": False}  # Qwen3: no <think> block; ignored by other templates
    try:
        return tok.apply_chat_template(build_messages(post), tokenize=False, add_generation_prompt=True, **kw)
    except TypeError:
        return tok.apply_chat_template(build_messages(post), tokenize=False, add_generation_prompt=True)


@torch.no_grad()
def generate(model, tok, posts, batch_size=16, max_new_tokens=120):
    outs = []
    for i in range(0, len(posts), batch_size):
        texts = [prompt(tok, p) for p in posts[i:i + batch_size]]
        enc = tok(texts, return_tensors="pt", padding=True).to(model.device)
        gen = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tok.pad_token_id)
        outs += tok.batch_decode(gen[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
    return outs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--gold-metrics", help="if rows have 'output', write metrics JSON here")
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.input, encoding="utf-8") if l.strip()]
    model, tok = load(a.model_dir)
    raw = generate(model, tok, [r["input"] for r in rows], a.batch_size)
    parsed = [parse_output(t) for t in raw]
    with open(a.output, "w", encoding="utf-8") as f:
        for r, (obj, _) in zip(rows, parsed):
            f.write(json.dumps({"id": r["id"], "output": obj}, ensure_ascii=False) + "\n")
    if a.gold_metrics and all("output" in r for r in rows):
        m = score([r["output"] for r in rows], [p for p, _ in parsed], [v for _, v in parsed])
        json.dump(m, open(a.gold_metrics, "w"), indent=2)
        print(json.dumps(m, indent=2))


if __name__ == "__main__":
    main()
