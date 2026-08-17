---
name: unicode-path
description: Resolve and enumerate files whose paths contain Chinese or other non-ASCII characters when a shell, terminal, or AI command has corrupted the path. Use only for path identity and filesystem metadata; do not use it to read, extract, convert, edit, or fill file contents.
---

# Unicode Path

Use this skill only when the path itself is unreliable: Chinese characters become mojibake, a quoted path is re-parsed, or a command cannot address a non-ASCII file reliably.

## Workflow

1. Enumerate candidates without opening their contents:

   ```powershell
   python scripts/path_bridge.py list --root "C:\资料" --contains "报告"
   ```

   Add `--max-depth N` when recursive enumeration should stop after depth `N` (`0` means files directly under the root). The command returns every match in stable order; never infer a single file from a fuzzy match.
2. Validate the exact path selected by the user or by an unambiguous listing:

   ```powershell
   python scripts/path_bridge.py resolve --path "C:\资料\年度报告.docx"
   ```

3. Pass the returned `absolute` path to the native capability that will perform the requested file operation. This skill stops at path resolution.

## Contract

- Emit UTF-8 JSON with `ensure_ascii=False` and the shape `{version, ok, matches, errors}`.
- Preserve the path supplied by the caller; do not normalize Unicode, guess encodings, convert shell dialects, or auto-select among candidates.
- Use only Python's standard library and filesystem metadata. Do not start subprocesses, install packages, access the network, or open file contents.
- Treat missing or inaccessible paths as explicit errors; treat multiple `list` matches as an ambiguity that requires a more precise path.
- Do not add document-format handling here. Reading or writing a document belongs to the caller's own capability.

The implementation is `scripts/path_bridge.py`; it has no runtime dependencies.
