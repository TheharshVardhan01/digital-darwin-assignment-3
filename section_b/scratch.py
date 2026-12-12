"""Rotary position embedding from scratch (rotate-half layout, as in Hugging Face Llama)."""
import torch


def apply_rope(x: torch.Tensor, positions: torch.Tensor, base: float = 10000.0) -> torch.Tensor:
    """x: (batch, heads, seq, head_dim), head_dim even. positions: int tensor (seq,) or (batch, seq).

    Dimension i is paired with i + head_dim/2 and rotated by angle pos * base^(-2i/head_dim),
    i = 0 .. head_dim/2 - 1.  Returns a tensor with the same shape and dtype as x.
    """
    b, h, s, d = x.shape
    if d % 2:
        raise ValueError("head_dim must be even")
    half = d // 2
    # compute in float32 (fp16 angles lose precision at large positions), cast back at the end
    inv_freq = base ** (-torch.arange(0, half, device=x.device, dtype=torch.float32) * 2 / d)  # (half,)
    pos = positions.to(device=x.device, dtype=torch.float32)
    if pos.dim() == 1:
        pos = pos.unsqueeze(0)                       # (1, seq) -> broadcasts over batch
    angles = pos[..., None] * inv_freq               # (B or 1, seq, half)
    cos = torch.cat([angles.cos(), angles.cos()], dim=-1)[:, None]  # (B or 1, 1, seq, d) -> broadcasts over heads
    sin = torch.cat([angles.sin(), angles.sin()], dim=-1)[:, None]
    xf = x.float()
    rotated = torch.cat([-xf[..., half:], xf[..., :half]], dim=-1)  # rotate_half: (x1, x2) -> (-x2, x1)
    return (xf * cos + rotated * sin).to(x.dtype)
