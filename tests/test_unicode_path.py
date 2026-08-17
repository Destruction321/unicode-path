from json import loads
from subprocess import CompletedProcess, run
from sys import executable
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "path_bridge.py"


class UnicodePathCliTests(TestCase):
    def setUp(self) -> None:
        self.temp_dir = TemporaryDirectory()
        self.root = Path(self.temp_dir.name) / "资料 与数据 #1"
        self.root.mkdir()
        self.target = self.root / "年度报告 [甲]'😀'.docx"
        self.target.write_text("不应出现在路径工具输出中", encoding="utf-8")
        (self.root / "直接.txt").write_text("direct", encoding="utf-8")
        nested = self.root / "子目录"
        nested.mkdir()
        (nested / "备用报告.txt").write_text("nested", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def run_cli(self, *arguments: str) -> tuple[CompletedProcess[str], dict]:
        process = run(
            [executable, str(SCRIPT), *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="strict",
            check=False,
        )
        self.assertNotEqual(process.stdout, "")
        self.assertEqual(process.stderr, "")
        return process, loads(process.stdout)

    def test_resolve_preserves_exact_unicode_path(self) -> None:
        process, payload = self.run_cli("resolve", "--path", str(self.target))

        self.assertEqual(process.returncode, 0)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["errors"], [])
        match = payload["matches"][0]
        self.assertEqual(Path(match["absolute"]), self.target.absolute())
        self.assertEqual(match["name"], self.target.name)
        self.assertEqual(match["kind"], "file")
        self.assertIn("年度报告", process.stdout)
        self.assertNotIn("不应出现在路径工具输出中", process.stdout)

    def test_list_filters_without_auto_selecting(self) -> None:
        process, payload = self.run_cli(
            "list", "--root", str(self.root), "--contains", "报告"
        )

        self.assertEqual(process.returncode, 0)
        self.assertTrue(payload["ok"])
        self.assertEqual(len(payload["matches"]), 2)
        self.assertEqual(
            [item["name"] for item in payload["matches"]],
            ["备用报告.txt", "年度报告 [甲]'😀'.docx"],
        )

    def test_max_depth_zero_stays_at_root(self) -> None:
        process, payload = self.run_cli(
            "list", "--root", str(self.root), "--max-depth", "0"
        )

        self.assertEqual(process.returncode, 0)
        self.assertEqual(
            {item["name"] for item in payload["matches"]},
            {"直接.txt", "年度报告 [甲]'😀'.docx"},
        )

    def test_missing_path_returns_structured_error(self) -> None:
        process, payload = self.run_cli(
            "resolve", "--path", str(self.root / "不存在.txt")
        )

        self.assertEqual(process.returncode, 1)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["errors"][0]["code"], "missing_path")

    def test_empty_path_does_not_fall_back_to_current_directory(self) -> None:
        process, payload = self.run_cli("resolve", "--path", "")

        self.assertEqual(process.returncode, 1)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["errors"][0]["code"], "empty_path")

    def test_invalid_arguments_are_json(self) -> None:
        process, payload = self.run_cli("list", "--root", str(self.root), "--max-depth", "-1")

        self.assertEqual(process.returncode, 2)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["errors"][0]["code"], "invalid_arguments")


if __name__ == "__main__":
    main()
