# Section B — Fine-tuning a small model to turn job posts into JSON

Input: an Indian job post (80–200 words, English or Hinglish). Output: JSON with `role_category, work_mode, company,
location, min_experience_years, salary_lpa_max`, using `null` for anything not stated in the post.

- **Base model:** `Qwen/Qwen3-0.6B`, trained with LoRA (r=16, alpha=32, dropout 0.05) on
  q/k/v/o/gate/up/down, 2 epochs, fp16, on a free Colab T4.
- **Fine-tuned adapter:** <https://huggingface.co/HF_USERNAME/qwen3-0.6b-jobpost-json-lora> (TODO: link)

## Files
| File | What |
|---|---|
| `make_data.py` | Synthetic data generator (seed 7) → `data/train.jsonl` (1500), `val.jsonl` (200), `test.jsonl` (200) |
| `check_data.py` | Automatic label checks on all 1900 rows, and exports `data/review_100.csv` for the hand check |
| `common.py` | Prompt, JSON parsing and metrics, shared by training, evaluation and prediction |
| `train.py` | LoRA training with fp16 and loss only on answer tokens; saves `loss_curve.png` |
| `predict.py` | `python predict.py --model-dir <folder or HF repo> --input test.jsonl --output preds.jsonl` |
| `train_colab.ipynb` | The Colab notebook that ran everything: base eval, training, fine-tuned eval, HF upload |
| `scratch.py`, `test_scratch.py` | `apply_rope` from scratch, with 6 tests |
| `answers.md` | Q1–Q4 with working |
| `results/` | Metrics JSON, predictions, loss curve and the package versions used on Colab |

## Install
```bash
pip install -r requirements.txt      # Python 3.11; a CUDA GPU is recommended (CPU works but is slow)
```

## How the data was made
- **Labels first, then text.** For each row the generator first draws the labels: category, work mode, and a
  company, city, experience and salary, each left out (null) with a probability of 10–20%. It then writes the
  post from those labels, so every label is correct by construction and nothing depends on noisy LLM labelling.
- **Variety:**
  - 8 categories with 4–7 job titles each
  - 30 made-up companies and 18 Indian cities
  - 6 ways of writing experience ("3-5 years", "3+ yrs", "Kam se kam 3 saal", "Freshers welcome" → 0)
  - 7 salary formats ("8-12 LPA", "CTC upto 12 LPA", "Rs 8L - 12L p.a.", "12 LPA tak") → `salary_lpa_max` is the
    upper bound
  - several work-mode phrasings in English and Hinglish ("WFH", "office se kaam karna hoga", "kuch din office")

  Sentences are shuffled, and Hinglish filler and perks pad each post to 80–200 words.
- **Why not an LLM?** It is free, fast and reproducible (`python make_data.py --seed 7`), and the labels are exact.
  The trade-off is that template text is less varied than real posts (see Limitations).
- **Checks:**
  - `check_data.py` checks all 1900 rows (0 problems): valid labels, 80–200 words, unique IDs and texts, and that
    every non-null company, city and number actually appears in the post.
  - **Hand check:** I reviewed 100 random rows in `data/review_100.csv` (TODO, Harsh: fill in the `ok` and `note`
    columns and the summary here, for example "100/100 correct; noted …").

## How both models were tested
Both models get the same prompt (`common.SYSTEM` plus the post, using the Qwen3 chat template with thinking off),
greedy decoding and at most 120 new tokens, on the same 200 test rows:
```bash
python predict.py --model-dir Qwen/Qwen3-0.6B --input data/test.jsonl --output results/base_preds.jsonl --gold-metrics results/base_metrics.json
python train.py   --model Qwen/Qwen3-0.6B --data data --out outputs/lora --epochs 2
python predict.py --model-dir outputs/lora    --input data/test.jsonl --output results/ft_preds.jsonl   --gold-metrics results/ft_metrics.json
# straight from Hugging Face (the adapter is loaded and merged on top of the base model automatically):
python predict.py --model-dir HF_USERNAME/qwen3-0.6b-jobpost-json-lora --input data/test.jsonl --output results/hub_preds.jsonl --gold-metrics results/hub_metrics.json
```
Metrics (`common.score`):
- **Valid JSON:** share of outputs containing a JSON object that parses.
- **Field F1:** micro-F1 over non-null slots. A non-null prediction equal to the gold value is a TP; a non-null
  prediction that differs is an FP; a non-null gold value not matched is an FN. Strings are compared ignoring case
  and spaces, numbers by value.
- **Exact match:** all 6 fields correct, including the nulls.

## Results (test set, 200 rows)
| Model | Valid JSON | Field F1 | Exact match |
|---|---|---|---|
| Qwen3-0.6B base (no fine-tuning) | TBD | TBD | TBD |
| Qwen3-0.6B + LoRA (ours) | TBD | TBD | TBD |
| Same adapter loaded from Hugging Face | TBD | TBD | TBD |

Loss curve: `results/loss_curve.png`.

## 5 examples where the model was wrong
TBD, filled in from `results/ft_preds.jsonl`.

## Key choices
- **Qwen3-0.6B with LoRA, not QLoRA.** The model fits easily on a T4 in fp16, so 4-bit quantisation would only
  add noise and slow training. LoRA on all linear layers (about 10M trainable parameters) is plenty for a
  formatting and extraction task.
- **fp16, not bf16,** because the T4 has no bf16 support. The LoRA weights stay in fp32 (PEFT default), so the
  fp16 grad scaler works.
- **Loss masking.** Prompt tokens are labelled −100, so the model learns only to write the JSON.
- **The same prompt code for training and inference** (`predict.prompt`), so there is no train/test prompt mismatch.

## Limitations
The posts come from templates, so a model trained on them may overfit to those phrasings. Real job posts with
unseen salary formats (for example monthly pay in ₹, or "18-24 lakhs CTC") or several cities may score lower.
Adding LLM-paraphrased posts would be the next step.

## Scratch: `apply_rope`
`scratch.py` (under 50 lines, plain PyTorch) uses the rotate-half layout: dimension i is paired with i + d/2 and
has frequency base^(−2i/d). It accepts positions shaped (seq,) or (batch, seq), computes in fp32 and returns the
dtype of x. Tests: `python -m pytest -q test_scratch.py`. They check it against a loop-based reference, against
the Hugging Face Llama formula, identity at position 0, preserved norm, and that q·k depends only on the relative
position.
