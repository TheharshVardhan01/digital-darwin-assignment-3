"""pytest test_scratch.py - own tests for apply_rope."""
import math

import torch

from scratch import apply_rope


def reference(x, positions, base=10000.0):
    """Slow, loop-based version written straight from the definition."""
    out = x.clone().double()
    b, h, s, d = x.shape
    pos = positions if positions.dim() == 2 else positions.expand(b, s)
    for bi in range(b):
        for si in range(s):
            p = pos[bi, si].item()
            for i in range(d // 2):
                th = p * base ** (-2 * i / d)
                x1, x2 = x[bi, :, si, i].double(), x[bi, :, si, i + d // 2].double()
                out[bi, :, si, i] = x1 * math.cos(th) - x2 * math.sin(th)
                out[bi, :, si, i + d // 2] = x2 * math.cos(th) + x1 * math.sin(th)
    return out


def test_matches_reference_1d_positions():
    torch.manual_seed(0)
    x = torch.randn(2, 3, 5, 8)
    pos = torch.arange(5)
    assert torch.allclose(apply_rope(x, pos).double(), reference(x, pos), atol=1e-5)


def test_matches_reference_batched_positions():
    torch.manual_seed(1)
    x = torch.randn(2, 2, 4, 6)
    pos = torch.tensor([[0, 1, 2, 3], [7, 3, 100, 5]])
    assert torch.allclose(apply_rope(x, pos, base=500.0).double(), reference(x, pos, 500.0), atol=1e-4)


def test_position_zero_is_identity_and_shape_dtype_kept():
    x = torch.randn(1, 2, 3, 4, dtype=torch.float16)
    y = apply_rope(x, torch.zeros(3, dtype=torch.long))
    assert y.shape == x.shape and y.dtype == torch.float16 and torch.equal(y, x)


def test_norm_preserved():
    x = torch.randn(1, 4, 16, 32)
    y = apply_rope(x, torch.arange(16) * 37)
    assert torch.allclose(x.norm(dim=-1), y.norm(dim=-1), atol=1e-4)


def test_relative_property():
    """q.k after RoPE depends only on the position difference."""
    torch.manual_seed(2)
    q, k = torch.randn(1, 1, 1, 8), torch.randn(1, 1, 1, 8)
    dot = lambda m, n: (apply_rope(q, torch.tensor([m])) * apply_rope(k, torch.tensor([n]))).sum()
    assert torch.allclose(dot(3, 1), dot(10, 8), atol=1e-5)


def test_matches_hf_llama_formula():
    """Same as the Hugging Face Llama implementation (rotate_half + cos/sin cat)."""
    torch.manual_seed(3)
    x, pos, d = torch.randn(2, 2, 6, 8), torch.arange(6), 8
    inv = 1.0 / (10000 ** (torch.arange(0, d, 2).float() / d))
    emb = torch.cat([pos[:, None].float() * inv, pos[:, None].float() * inv], dim=-1)
    rot = torch.cat([-x[..., d // 2:], x[..., :d // 2]], dim=-1)
    assert torch.allclose(apply_rope(x, pos), x * emb.cos() + rot * emb.sin(), atol=1e-6)
