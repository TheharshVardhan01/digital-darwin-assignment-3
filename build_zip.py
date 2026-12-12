"""Build HarshVardhan_code.zip (section_a/ + section_b/) without venvs, .git, caches, run outputs or secrets."""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {".venv", ".git", "__pycache__", "out", "outputs", ".pytest_cache"}
SKIP_FILES = {".env", "section_b_colab.zip"}
no_data = "--no-data" in sys.argv  # use if the ZIP is over Gmail's 25 MB limit (data stays on GitHub)

out = ROOT / "dist" / "HarshVardhan_code.zip"
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for sec in ("section_a", "section_b"):
        for f in sorted((ROOT / sec).rglob("*")):
            rel = f.relative_to(ROOT)
            if f.is_dir() or SKIP_DIRS & set(rel.parts) or f.name in SKIP_FILES or f.suffix == ".pyc":
                continue
            if no_data and "data" in rel.parts[1:2]:
                continue
            z.write(f, rel.as_posix())
print(out, f"{out.stat().st_size / 1e6:.2f} MB")
