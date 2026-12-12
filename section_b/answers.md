# Section B — Answers

Model: hidden size 2048, 16 layers, 32 query heads, 8 key/value heads, head size 64, MLP size 8192, r = 32, alpha = 32.
LoRA is applied to q, k, v, o, gate, up and down (no biases).

## Q1. Trainable LoRA parameters

A LoRA adapter on a linear layer `d_in → d_out` adds A (`r × d_in`) and B (`d_out × r`), so it has
**r · (d_in + d_out)** parameters.

Shapes:
- q_proj: 2048 → 32 heads × 64 = 2048
- k_proj and v_proj: 2048 → 8 KV heads × 64 = 512 (grouped-query attention)
- o_proj: 2048 → 2048
- gate_proj and up_proj: 2048 → 8192
- down_proj: 8192 → 2048

| Module | d_in | d_out | r·(d_in+d_out) |
|---|---|---|---|
| q_proj | 2048 | 2048 | 32 × 4096 = 131,072 |
| k_proj | 2048 | 512 | 32 × 2560 = 81,920 |
| v_proj | 2048 | 512 | 32 × 2560 = 81,920 |
| o_proj | 2048 | 2048 | 32 × 4096 = 131,072 |
| gate_proj | 2048 | 8192 | 32 × 10240 = 327,680 |
| up_proj | 2048 | 8192 | 32 × 10240 = 327,680 |
| down_proj | 8192 | 2048 | 32 × 10240 = 327,680 |
| **Per layer** | | | **1,409,024** |

**Total = 16 × 1,409,024 = 22,544,384 trainable parameters (≈ 22.5 M).**

## Q2. Scaling factors
- LoRA: alpha / r = 32 / 32 = **1.0**
- rsLoRA: alpha / √r = 32 / √32 = √32 ≈ **5.657**

rsLoRA divides by √r instead of r. The size of the update then stays stable as r grows, so higher ranks still
learn; with plain alpha/r, the update shrinks as r grows.

## Q3. Why divide attention scores by √d_k?
If q and k have independent entries with mean 0 and variance 1, then q·k = Σᵢ qᵢkᵢ is a sum of d_k terms, each with
variance 1. So **Var(q·k) = d_k**, and the standard deviation is √d_k. Here d_k = 64, so the
**standard deviation is √64 = 8**.

Without scaling, the logits fed to the softmax would typically be around ±8 to ±16. The softmax then saturates:
almost all the weight goes to one token and the gradients become very small. Dividing by √d_k = 8 brings the
scores back to variance 1, so attention stays soft and training stays stable whatever the head size.

## Q4. Why is B initialised to zero? What does `merge_and_unload()` do?
- **B = 0, with A random (Kaiming/Gaussian).** The update ΔW = (alpha/r)·B·A is exactly zero at step 0, so the
  model starts as the unchanged pretrained model. Fine-tuning begins from the base model's behaviour rather than
  from random noise added to it. Only one of the two matrices can be zero: the gradient for B is proportional to A,
  so a non-zero A lets B learn from the first step. If both were zero, neither would ever get a gradient.
- **`merge_and_unload()`** (PEFT) folds each adapter into its base weight, W ← W + (alpha/r)·B·A, then removes the
  LoRA modules and returns a plain `transformers` model. Inference then costs the same as the base model (no extra
  matmuls, no PEFT needed), and the merged model can be saved or served like any normal checkpoint. Merged weights
  can no longer be switched off; `unmerge` or keeping the adapter separate is needed for that.
