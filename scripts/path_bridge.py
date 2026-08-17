#!/usr/bin/env python3
"""在不打开文件内容的情况下枚举并验证 Unicode 路径。"""

from __future__ import annotations

from argparse import ArgumentTypeError, ArgumentParser
from collections.abc import Iterable, Iterator
from io import TextIOWrapper
from json import dumps
from sys import stdout, stderr
from pathlib import Path
from typing import NoReturn, TypedDict


VERSION = 1


class Result(TypedDict):
    """
    路径桥接命令的统一 JSON 返回结构。

    Attributes:
        version (int): 结果对象的版本号。
        ok (bool): 命令是否成功。
        matches (list[dict[str, str]]): 匹配到的路径记录列表。
        errors (list[dict[str, str]]): 结构化错误记录列表。
    """
    version: int
    ok: bool
    matches: list[dict[str, str]]
    errors: list[dict[str, str]]


# 结果构造与输出辅助（私有）
def _configure_stdio() -> None:
    """让 Windows shell 和重定向管道中的 JSON 输出保持确定性。"""
    for stream in (stdout, stderr):
        if not isinstance(stream, TextIOWrapper):
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="strict")
        except ValueError:
            pass


def _error(code: str, message: str, path: str | None = None) -> dict[str, str]:
    """
    构造一条结构化错误记录。

    Args:
        code (str): 稳定的错误码。
        message (str): 面向调用方的错误说明。
        path (str | None): 关联的文件系统路径，可选。

    Returns:
        item (dict[str, str]): 包含错误码、消息和可选路径的字典。
    """
    item = {"code": code, "message": message}
    if path is not None:
        item["path"] = path
    return item


def _result(ok: bool,
            matches: list[dict[str, str]] | None = None,
            errors: list[dict[str, str]] | None = None) -> Result:
    """
    构造统一的命令结果对象。

    Args:
        ok (bool): 命令是否成功。
        matches (list[dict[str, str]] | None): 匹配到的路径记录，可选。
        errors (list[dict[str, str]] | None): 结构化错误记录，可选。

    Returns:
        result (Result): 包含版本、成功状态、匹配项和错误项的结果对象。
    """
    return {
        "version": VERSION,
        "ok": ok,
        "matches": matches or [],
        "errors": errors or [],
    }


def _entry(path: Path, kind: str, relative: Path | None = None) -> dict[str, str]:
    """
    将文件系统路径转换为匹配项记录。

    Args:
        path (Path): 要记录的绝对路径。
        kind (str): 路径类型，例如 ``file``、``directory`` 或 ``other``。
        relative (Path | None): 相对于扫描根目录的路径，可选。

    Returns:
        item (dict[str, str]): 包含绝对路径、类型、名称和可选相对路径的字典。
    """
    item = {"absolute": str(path), "kind": kind, "name": path.name}
    if relative is not None:
        item["relative"] = str(relative)
    return item


def _os_error(code: str, exc: OSError, path: str) -> dict[str, str]:
    """
    将操作系统异常转换为结构化错误记录。

    Args:
        code (str): 稳定的错误码。
        exc (OSError): 捕获到的操作系统异常。
        path (str): 发生错误时关联的路径。

    Returns:
        item (dict[str, str]): 包含错误码、系统错误消息和路径的字典。
    """
    detail = exc.strerror or str(exc)
    return _error(code, detail, path)


# 路径扫描辅助（私有）
def _iter_files(root: Path,
                max_depth: int | None,
                errors: list[dict[str, str]]) -> Iterator[Path]:
    """
    遍历 *root* 下的文件，并收集遍历过程中的错误。

    Args:
        root (Path): 要扫描的绝对根目录。
        max_depth (int | None): 最大目录深度； ``None`` 表示不限制。
        errors (list[dict[str, str]]): 用于追加遍历错误的可变列表。

    Yields:
        path (Iterator[Path]): 按稳定顺序发现的文件路径。
    """
    def onerror(exc: OSError) -> None:
        """
        记录一次目录遍历错误。
        
        Args:
            exc (OSError): 捕获到的操作系统异常。
        """
        errors.append(
            _os_error("walk_error", exc, getattr(exc, "filename", None) or str(root))
        )

    try:
        for current, directories, filenames in root.walk(
            top_down=True, on_error=onerror, follow_symlinks=False
        ):
            depth = len(current.relative_to(root).parts)
            directories.sort(key=lambda value: (value.casefold(), value))
            filenames.sort(key=lambda value: (value.casefold(), value))
            if max_depth is not None and depth >= max_depth:
                directories[:] = []
            for filename in filenames:
                candidate = current / filename
                # 当 follow_symlinks 为 False 时，Path.walk() 会把目录符号链接
                # 放入 filenames；这里保持原有的仅返回文件行为。
                if candidate.is_symlink() and candidate.is_dir():
                    continue
                yield candidate

    except OSError as exc:
        errors.append(_os_error("walk_error", exc, str(root)))


def _collect_matches(root: Path,
                     candidates: Iterable[Path],
                     contains: str | None) -> list[dict[str, str]]:
    """
    筛选候选路径并构造稳定排序的匹配项。

    Args:
        root (Path): 扫描使用的绝对根目录。
        candidates (Iterable[Path]): 待筛选的文件路径迭代器。
        contains (str | None): 要在相对路径中查找的字面子串，可选。

    Returns:
        paths (list[dict[str, str]]): 按相对路径排序的匹配项列表。
    """
    matches: list[dict[str, str]] = []
    for candidate in candidates:
        relative = candidate.relative_to(root)
        relative_text = str(relative)
        if contains is not None and contains not in relative_text:
            continue
        matches.append(_entry(candidate, "file", relative))
    matches.sort(key=lambda item: (item["relative"].casefold(), item["relative"]))
    return matches


# 公开路径接口
def list_paths(root_text: str,
               contains: str | None = None,
               max_depth: int | None = None) -> Result:
    """
    列出根目录下的文件路径，不打开任何文件。

    Args:
        root_text (str): 要扫描的根目录路径。
        contains (str | None): 要在相对路径中查找的字面子串，可选。
        max_depth (int | None): 最大目录深度； ``0`` 表示只扫描根目录，可选。

    Returns:
        result (Result): 统一结果对象。成功时包含匹配项；失败或部分失败时包含结构化错误。
    """
    if not root_text:
        return _result(
            False,
            errors=[_error("empty_path", "Root path must not be empty")]
        )
    root = Path(root_text).absolute()
    errors: list[dict[str, str]] = []
    try:
        if not root.exists():
            return _result(
                False,
                errors=[_error("missing_root", "Root path does not exist", str(root))]
            )
        if not root.is_dir():
            return _result(
                False,
                errors=[
                    _error("not_directory", "Root path is not a directory", str(root))
                ]
            )
    except OSError as exc:
        return _result(False, errors=[_os_error("root_error", exc, str(root))])

    matches = _collect_matches(
        root, _iter_files(root, max_depth, errors), contains
    )
    return _result(not errors, matches, errors)


def resolve_path(path_text: str) -> Result:
    """
    验证一个精确路径，并只报告其文件系统类型。

    Args:
        path_text (str): 要验证的精确路径。

    Returns:
        result (Result): 统一结果对象。成功时包含路径类型；路径不存在或无法访问时包含错误。
    """
    if not path_text:
        return _result(False, errors=[_error("empty_path", "Path must not be empty")])
    path = Path(path_text).absolute()
    try:
        if not path.exists():
            return _result(
                False,
                errors=[_error("missing_path", "Path does not exist", str(path))]
            )
        if path.is_file():
            kind = "file"
        elif path.is_dir():
            kind = "directory"
        else:
            kind = "other"
        return _result(True, [_entry(path, kind)])
    except OSError as exc:
        return _result(False, errors=[_os_error("path_error", exc, str(path))])


# 命令行辅助（私有）
def _nonnegative(value: str) -> int:
    """
    将命令行深度参数解析为非负整数。

    Args:
        value (str): 待解析的字符串。

    Returns:
        number (int): 解析得到的非负整数。

    Raises:
        not-an-integer (ArgumentTypeError): ``value`` 不是非负整数时。
    """
    try:
        number = int(value)
    except ValueError as exc:
        raise ArgumentTypeError("max depth must be an integer") from exc
    if number < 0:
        raise ArgumentTypeError("max depth must be non-negative")
    return number


class _ArgumentParser(ArgumentParser):
    """将参数解析错误转换为统一 JSON 结果的解析器。"""
    def error(self, message: str) -> NoReturn:
        """以 JSON 形式报告参数解析错误。

        Args:
            message (str): argparse 生成的错误说明。

        Raises:
            exit(2) (SystemExit): 始终以状态码 2 终止命令行处理。
        """
        _emit(_result(False, errors=[_error("invalid_arguments", message)]))
        raise SystemExit(2)


def _parser() -> ArgumentParser:
    """
    创建命令行参数解析器。

    Returns:
        parser (ArgumentParser): 配置完成的命令行参数解析器。
    """
    parser = _ArgumentParser(
        description="Resolve Unicode paths without reading file contents"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    listing = commands.add_parser("list", help="list file paths below a directory")
    listing.add_argument("--root", required=True, help="directory to enumerate")
    listing.add_argument("--contains", help="literal substring to match in relative paths")
    listing.add_argument("--max-depth", type=_nonnegative, help="maximum directory depth")

    resolving = commands.add_parser("resolve", help="validate one exact path")
    resolving.add_argument("--path", required=True, help="exact path to validate")
    return parser


def _emit(payload: Result) -> None:
    """
    将结果对象以 UTF-8 JSON 输出到标准输出。

    Args:
        payload (Result): 要序列化并输出的结果对象。
    """
    print(dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)


# 命令行入口
def main(argv: list[str] | None = None) -> int:
    """
    执行命令行入口。

    Args:
        argv (list[str] | None): 命令行参数列表； ``None`` 表示读取进程参数。

    Returns:
        status (int): 成功返回 ``0``，命令执行失败返回 ``1``。

    Raises:
        exit(2) (SystemExit): 参数解析失败时由参数解析器抛出，状态码为 ``2``。
    """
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
