#!/usr/bin/env python3
"""Enumerate and validate Unicode paths without opening file contents."""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
from pathlib import Path
from typing import Any, NoReturn


VERSION = 1


def _configure_stdio() -> None:
    """Make JSON output deterministic on Windows shells and redirected pipes."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            try:
                stream.reconfigure(encoding="utf-8", errors="strict")
            except ValueError:
                pass


def _error(code: str, message: str, path: str | None = None) -> dict[str, str]:
    item = {"code": code, "message": message}
    if path is not None:
        item["path"] = path
    return item


def _result(
    ok: bool,
    matches: list[dict[str, str]] | None = None,
    errors: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    return {
        "version": VERSION,
        "ok": ok,
        "matches": matches or [],
        "errors": errors or [],
    }


def _absolute(value: str) -> Path:
    """Convert a command-line path using the host filesystem API only."""
    return Path(os.path.abspath(os.fspath(Path(value))))


def _entry(path: Path, kind: str, relative: Path | None = None) -> dict[str, str]:
    item = {"absolute": str(path), "kind": kind, "name": path.name}
    if relative is not None:
        item["relative"] = str(relative)
    return item


def _os_error(code: str, exc: OSError, path: str) -> dict[str, str]:
    detail = exc.strerror or str(exc)
    return _error(code, detail, path)


def list_paths(root_text: str, contains: str | None = None, max_depth: int | None = None) -> dict[str, Any]:
    """List file paths below *root_text* without opening any file."""
    if not root_text:
        return _result(False, errors=[_error("empty_path", "Root path must not be empty")])
    root = _absolute(root_text)
    errors: list[dict[str, str]] = []
    try:
        if not root.exists():
            return _result(False, errors=[_error("missing_root", "Root path does not exist", str(root))])
        if not root.is_dir():
            return _result(False, errors=[_error("not_directory", "Root path is not a directory", str(root))])
    except OSError as exc:
        return _result(False, errors=[_os_error("root_error", exc, str(root))])

    matches: list[dict[str, str]] = []

    def onerror(exc: OSError) -> None:
        errors.append(_os_error("walk_error", exc, getattr(exc, "filename", None) or str(root)))

    try:
        for directory, directories, filenames in os.walk(
            root, topdown=True, onerror=onerror, followlinks=False
        ):
            current = Path(directory)
            depth = len(current.relative_to(root).parts)
            directories.sort(key=lambda value: (value.casefold(), value))
            filenames.sort(key=lambda value: (value.casefold(), value))
            if max_depth is not None and depth >= max_depth:
                directories[:] = []
            for filename in filenames:
                candidate = current / filename
                relative = candidate.relative_to(root)
                relative_text = str(relative)
                if contains is not None and contains not in relative_text:
                    continue
                matches.append(_entry(candidate, "file", relative))
    except OSError as exc:
        errors.append(_os_error("walk_error", exc, str(root)))

    matches.sort(key=lambda item: (item["relative"].casefold(), item["relative"]))
    return _result(not errors, matches, errors)


def resolve_path(path_text: str) -> dict[str, Any]:
    """Validate one exact path and report only its filesystem kind."""
    if not path_text:
        return _result(False, errors=[_error("empty_path", "Path must not be empty")])
    path = _absolute(path_text)
    try:
        if not path.exists():
            return _result(False, errors=[_error("missing_path", "Path does not exist", str(path))])
        if path.is_file():
            kind = "file"
        elif path.is_dir():
            kind = "directory"
        else:
            kind = "other"
        return _result(True, [_entry(path, kind)])
    except OSError as exc:
        return _result(False, errors=[_os_error("path_error", exc, str(path))])


def _nonnegative(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("max depth must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("max depth must be non-negative")
    return number


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        _emit(_result(False, errors=[_error("invalid_arguments", message)]))
        raise SystemExit(2)


def _parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(description="Resolve Unicode paths without reading file contents")
    commands = parser.add_subparsers(dest="command", required=True)

    listing = commands.add_parser("list", help="list file paths below a directory")
    listing.add_argument("--root", required=True, help="directory to enumerate")
    listing.add_argument("--contains", help="literal substring to match in relative paths")
    listing.add_argument("--max-depth", type=_nonnegative, help="maximum directory depth")

    resolving = commands.add_parser("resolve", help="validate one exact path")
    resolving.add_argument("--path", required=True, help="exact path to validate")
    return parser


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = _parser().parse_args(argv)
    if args.command == "list":
        payload = list_paths(args.root, args.contains, args.max_depth)
    else:
        payload = resolve_path(args.path)
    _emit(payload)
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
