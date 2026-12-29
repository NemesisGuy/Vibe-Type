# scripts/phase0_gguf_inventory.py
"""Phase 0 spike: catalogue NeuTTS Mini 1 GGUF tensors + C++ runtime size.

Run: .venv\\Scripts\\python.exe scripts\\phase0_gguf_inventory.py
Writes docs/PHASE0_INVENTORY.md (tensor names/shapes + runtime file sizes).
"""
import os

from gguf import GGUFReader

BASE = os.path.join("models", "neutts")
FILES = ["neutts-backbone-q8_0.gguf", "neutts-decoder-q8_0.gguf",
         "neutts-voice-encoder-q8_0.gguf"]
RUNTIME_SRC = r"C:\Users\Reign\Documents\Python Projects\neutts-port\runtime\src"


def inventory():
    lines = ["# Phase 0 Inventory: NeuTTS Mini 1 GGUF + Runtime", ""]
    for fn in FILES:
        path = os.path.join(BASE, fn)
        r = GGUFReader(path)
        lines.append(f"## {fn} — {len(r.tensors)} tensors, "
                     f"{os.path.getsize(path) // 1024} KB")
        lines.append("")
        # Header meta (architecture scalars only, skip giant vocab arrays)
        skip_keys = ("tok_vocab", "qwen.tokens", "qwen.token_type", "qwen.merges",
                     "post.a", "post.b", "spm.pieces", "spm.scores", "spm.types",
                     "languages", "r50")
        for key, field in r.fields.items():
            if any(k in key for k in skip_keys):
                continue
            parts = []
            for part in field.parts:
                if isinstance(part, bytes):
                    try:
                        parts.append(part.decode("utf-8"))
                        continue
                    except UnicodeDecodeError:
                        parts.append("?")
                else:
                    parts.append(str(part))
            joined = " ".join(p for p in parts if p.strip() and p not in
                               ("[", "]"))
            if joined:
                lines.append(f"- `{key}` = {joined[:160]}")
        lines.append("")
        lines.append("| Tensor | Shape (GGUF order) |")
        lines.append("|---|---|")
        for t in r.tensors:
            lines.append(f"| `{t.name}` | {list(t.shape)} |")
        lines.append("")
    # Runtime C++ size (core model files only, excluding ggml/text stacks)
    lines.append("## Runtime C++ (core model files, in neutts-port clone)")
    lines.append("")
    core_files = [
        "runtime/src/runtime/models/minitts/minitts.cpp",
        "runtime/src/runtime/models/minitts/minitts.h",
        "runtime/src/runtime/models/minitts/minidec.cpp",
        "runtime/src/runtime/models/minitts/minidec.h",
        "runtime/src/runtime/models/minitts/ops.cpp",
        "runtime/src/runtime/models/minitts/ops.h",
        "runtime/src/runtime/models/minitts/voice_encoder.cpp",
        "runtime/src/runtime/models/minitts/voice_make.cpp",
        "runtime/src/engine/neutts_mini.cpp",
        "runtime/include/neutts.h",
        "runtime/src/neutts.cpp",
        "runtime/src/written_text.cpp",
    ]
    root = r"C:\Users\Reign\Documents\Python Projects\neutts-port"
    total_lines = 0
    total_bytes = 0
    for rel in core_files:
        p = os.path.join(root, rel.replace("/", os.sep))
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                n = sum(1 for _ in f)
            kb = os.path.getsize(p) // 1024
            total_lines += n
            total_bytes += os.path.getsize(p)
            lines.append(f"- `{rel}` — {n} lines, {kb} KB")
        else:
            lines.append(f"- `{rel}` — MISSING")
    lines.append(f"- **Total core: {total_lines} lines, {total_bytes // 1024} KB**")
    lines.append("")
    lines.append("Text frontend (9-language normalisers + ICU num2words + tokenizers) "
                 "lives under `runtime/src/runtime/text/` — several hundred files; "
                 "an ONNX port must re-implement or port the English subset at minimum.")
    return "\n".join(lines) + "\n"


def main():
    doc = inventory()
    out = os.path.join("docs", "PHASE0_INVENTORY.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(doc)
    print(doc[:6000])
    print(f"\n... full inventory written to {out}")
    print(f"({len(doc.splitlines())} lines total)")


if __name__ == "__main__":
    main()
