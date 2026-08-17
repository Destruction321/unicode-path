# unicode-path 项目规则

本仓库只维护 `unicode-path`：在终端或 AI 命令损坏中文及其他非 ASCII 路径时，枚举候选并验证精确路径。文件内容的读取、解析、转换和写入由调用方自己的能力负责。

## 范围边界

- 允许：路径枚举、精确路径验证、文件/目录类型等元数据、UTF-8 JSON 输出。
- 禁止：打开文件内容、文档格式处理、模板填写、Office/COM、转换器、依赖自动安装、网络和子进程。
- 本仓库不维护 `read_documents`、`template-write` 或私有 `format-markdown`。
- 超出“保持路径身份与元数据”范围的新需求，应另建项目或 Skill。

## 目录

```text
unicode-path/
├── AGENTS.md
├── README.md
├── SKILL.md
├── agents/openai.yaml
├── scripts/path_bridge.py
└── tests/test_unicode_path.py
```

## 开发规则

- 只使用 Python 标准库；脚本保持在约 200 行以内。
- 路径交给 `pathlib`/`os`，不要手工编码、解码、Unicode 归一化或猜测 shell 路径。
- `list` 必须返回所有候选，不能模糊自动选择；`resolve` 只验证调用方给出的精确路径。
- 工具不得读取或修改文件内容；测试使用临时合成样本，不使用真实文档。

## 验证

在仓库根目录运行：

```powershell
python -m unittest discover -s tests -v
python C:\Users\TNTKarma\.codex\skills\.system\skill-creator\scripts\quick_validate.py .
git diff --check
```

交付前还要确认不存在 Office 依赖、文档内容处理代码或网络/子进程调用。
