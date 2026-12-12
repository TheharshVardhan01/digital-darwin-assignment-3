# Section B — Fine-tuning a small model to turn job posts into JSON

Input: an Indian job post (80–200 words, English or Hinglish). Output: JSON with `role_category, work_mode, company,
location, min_experience_years, salary_lpa_max`, using `null` for anything not stated in the post.

- **Base model:** `Qwen/Qwen3-0.6B`, trained with LoRA (r=16, alpha=32, dropout 0.05) on
  q/k/v/o/gate/up/down, 2 epochs, fp16, on a free Colab T4.
- **Fine-tuned adapter:** <https://huggingface.co/Theharshvardhan/qwen3-0.6b-jobpost-json-lora> (LoRA adapter; `predict.py` loads it straight from the Hub)

## Files
| File | What |
|---|---|
| `make_data.py` | Synthetic data generator (seed 7) → `data/train.jsonl` (1500), `val.jsonl` (200), `test.jsonl` (200) |
| `make_challenge.py` | 30 hand-written posts in new phrasings → `data/challenge.jsonl` (see Results) |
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
  - **Hand check:** I read 100 random rows (`data/review_100.csv`, sampled with seed 0 across train, val and test)
    and compared each label with its post. **100/100 were correct.** This is expected, because labels are chosen
    before the text is written. What the check does not cover is how realistic the posts are; the hand-written
    challenge set below tests that.

## How both models were tested
Both models get the same prompt (`common.SYSTEM` plus the post, using the Qwen3 chat template with thinking off),
greedy decoding and at most 120 new tokens, on the same 200 test rows:
```bash
python predict.py --model-dir Qwen/Qwen3-0.6B --input data/test.jsonl --output results/base_preds.jsonl --gold-metrics results/base_metrics.json
python train.py   --model Qwen/Qwen3-0.6B --data data --out outputs/lora --epochs 2
python predict.py --model-dir outputs/lora    --input data/test.jsonl --output results/ft_preds.jsonl   --gold-metrics results/ft_metrics.json
# the same two predict commands with --input data/challenge.jsonl give results/*_challenge*.json(l)
# straight from Hugging Face (the adapter is loaded and merged on top of the base model automatically):
python predict.py --model-dir Theharshvardhan/qwen3-0.6b-jobpost-json-lora --input data/test.jsonl --output results/hub_preds.jsonl --gold-metrics results/hub_metrics.json
```
Metrics (`common.score`):
- **Valid JSON:** share of outputs containing a JSON object that parses.
- **Field F1:** micro-F1 over non-null slots. A non-null prediction equal to the gold value is a TP; a non-null
  prediction that differs is an FP; a non-null gold value not matched is an FN. Strings are compared ignoring case
  and spaces, numbers by value.
- **Exact match:** all 6 fields correct, including the nulls.

## Results
I trained on the Colab T4 twice with the same seed, and both runs gave identical test-set numbers. The files in
`results/` are from the second run.

| Model | Data | Valid JSON | Field F1 | Exact match |
|---|---|---|---|---|
| Qwen3-0.6B base (no fine-tuning) | test set, 200 rows (in-distribution) | 0.970 | 0.785 | 0.165 |
| Qwen3-0.6B + LoRA (ours) | test set, 200 rows (in-distribution) | **1.000** | **1.000** | **1.000** |
| Qwen3-0.6B base (no fine-tuning) | challenge set, 30 hand-written rows | 1.000 | 0.727 | 0.133 |
| Qwen3-0.6B + LoRA (ours) | challenge set, 30 hand-written rows | 1.000 | **0.874** | **0.500** |

Per-field accuracy is in `results/*_metrics.json`. On the challenge set, fine-tuning raises role_category accuracy
from 0.40 to 0.87 and salary_lpa_max from 0.50 to 0.67.

**How to read this.**
- **The 100% on the test set is not a real-world score.** The test rows come from the same templates as training,
  and the loss curve (`results/loss_curve.png`) falls to about 0 within roughly 100 steps: the model learned the
  templates exactly.
- **The challenge set is the honest measure.** I wrote 30 posts by hand (`make_challenge.py`,
  `data/challenge.jsonl`) using phrasing the generator never produces: monthly pay, "lakhs CTC", rupee amounts,
  number words, city aliases and job titles not seen in training. Fine-tuning still helps a lot there (exact match
  13% → 50%), but half the posts have at least one error.
- **Base model errors.** It puts roles in the wrong category (often "product"), fills in made-up values for missing fields ("city", "India", salary 10000) and
  guesses "remote" when no work mode is given.

## 5 examples where the fine-tuned model was wrong (challenge set)
| id | Post (excerpt) | Gold | Predicted | Why |
|---|---|---|---|---|
| ch001 | "Hiring a **Recruiter** … Salary **Rs 25,000 - 35,000 per month**" | finance_hr, salary 4.2 | software_engineering, 35 | "Recruiter" never appears in training (only "Talent Acquisition Specialist"), and "tech hiring team / engineers" pulls it toward software. Every training salary is in LPA, so the model copies the top number and never converts monthly pay (35,000 × 12 = 4.2 L). |
| ch003 | "**Senior Site Reliability Engineer** … uptime … **Rs 40,00,000 to Rs 55,00,000 per annum**" | software_engineering, 55 | operations, 5500000 | It copied the rupee amount instead of converting it to lakhs (55,00,000 = 55 L), because training never shows rupee figures. "Uptime / on-call / infrastructure" sounds like operations, and "SRE" is not among the training titles. |
| ch013 | "UX Researcher … **Rs 1.5 lakh per month**" | salary 18 | 1.5 | It treats "lakh" as already per year. Per-month and per-year phrases look almost the same, and the model never learned to multiply by 12. |
| ch025 | "Key Account Manager … **Kam se kam teen saal** ka experience … 9-13 LPA. **Crunchy Desi Pvt Ltd.**" | company "Crunchy Desi Pvt Ltd", exp 3 | company = the Hinglish experience sentence, exp 9 | Training posts always name the company in the first sentence ("X is hiring"), so a company placed at the end is missed and a nearby sentence is copied instead. "teen" (three) is a number word that never appears in training, so it took 9 from "9-13 LPA". |
| ch018 | "**Brand Manager** … media budget of Rs 30 crore … CTC no bar" | marketing | finance_hr | Money words (budget, crore, CTC) push it toward finance. "Brand Manager" is in the training titles, but always next to campaign and social-media duties, not budgets. |

Other errors follow the same three patterns:
- **Salary units** (9 of the 15 wrong rows): monthly pay read as yearly, rupee figures not converted.
- **Places named differently from training:** Bhiwandi "near Mumbai" was predicted as Mumbai, and "Delhi NCR" kept
  its "NCR".
- **Hard-to-label posts:** "Fixed 16 LPA + 8 LPA variable" (I labelled 24 and the model said 16), and a "remote-first"
  post that mentions Bengaluru office meetups.

A few of these gold labels are debatable, which is a limitation of the challenge set itself.

**What would fix them:** add paraphrased posts (written by an LLM, with labels checked by hand) that use monthly
and rupee salary formats and give the converted value. Also vary where the company name appears, add number words
in Hindi and English, and add more job titles for each category. The cheapest fix for units is to have the model
output the raw salary amount and unit, and convert in code.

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
