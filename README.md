# Thesis Doctor

本地优先、隐私友好的 DOCX 论文格式体检助手。

Thesis Doctor 读取 Word 论文文档，检查标题层级、图表编号、参考文献编号、常见提交前格式风险，并生成可交付的本地报告。项目只做格式规范与结构一致性检查，不代写、不降重、不润色正文、不伪造数据或参考文献。

[English README](README_EN.md)

## 项目亮点

- **本地处理**：默认在本机运行，不上传用户论文。
- **DOCX 结构解析**：读取段落、表格、样式、编号和参考文献区域。
- **参考格式对照**：支持论文 DOCX 与参考格式 DOCX 的本地对比检查。
- **报告交付**：输出 `report.html`、`issues.xlsx`、`summary.json`、`selfcheck_report.md` 等文件。
- **本地 Web 流程**：支持双文件上传、预检、模拟支付状态、后台任务队列、进度轮询、历史订单和过期清理。
- **隐私防护**：交付包默认不包含原始 DOCX，日志和元数据不保存论文正文。

## 适用边界

适合：

- 毕业论文、课程论文、投稿文档的提交前格式体检。
- 本地私有化运行的报告生成流程。
- 演示一个从 CLI 到本地 Web、从规则引擎到异步队列的完整 Python 产品化项目。

不适合，也不会提供：

- 论文代写、改写、润色正文、降重规避。
- 编造实验数据、伪造结论、伪造参考文献。
- 承诺通过查重、盲审、答辩或学校审核。
- 未经授权长期保存、传播或训练用户论文。

## 架构概览

```mermaid
flowchart LR
  A["DOCX thesis"] --> B["CLI / local web upload"]
  C["Reference format DOCX"] --> B
  B --> D["Role precheck"]
  D --> E["Rule engine and reference compare"]
  E --> F["Report writer"]
  F --> G["report.html"]
  F --> H["issues.xlsx"]
  F --> I["delivery_pack.zip"]
  B --> J["Local async task queue"]
  J --> E
```

主要代码位于：

- `src/thesis_doctor/cli.py`：命令行入口。
- `src/thesis_doctor/local_web.py`：本地 Web 路由和响应。
- `src/thesis_doctor/local_order_store.py`：本地订单元数据。
- `src/thesis_doctor/local_task_queue.py`：本地异步任务队列。
- `src/thesis_doctor/local_storage.py`：存储路径抽象。
- `src/thesis_doctor/report_writer.py`：报告生成。
- `src/thesis_doctor/rule_engine.py`：规则检查。

## 快速开始

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .
```

查看命令：

```powershell
python -m thesis_doctor --help
```

运行演示：

```powershell
python -m thesis_doctor demo --out output/demo_report
```

分析单个 DOCX：

```powershell
python -m thesis_doctor analyze "path\to\thesis.docx" --out "output\report"
```

参考格式对照：

```powershell
python -m thesis_doctor compare `
  --thesis "path\to\thesis.docx" `
  --reference-format "path\to\reference_format.docx" `
  --out "output\reference_report"
```

最终本地试跑：

```powershell
python -m thesis_doctor trial-run `
  --thesis "path\to\thesis.docx" `
  --reference-format "path\to\reference_format.docx" `
  --out "output\trial_run" `
  --strict
```

## 本地 Web

```powershell
$env:PYTHONPATH = "src"
python -m thesis_doctor local-web
```

默认访问：

- 首页：`http://127.0.0.1:7860`
- 历史订单：`http://127.0.0.1:7860/orders`
- 队列状态：`http://127.0.0.1:7860/queue`

本地 Web 是产品化 MVP，不是线上支付系统。它使用模拟支付、本地文件系统和单进程后台队列，适合本机试用和演示。

## 输出文件

常见输出包括：

- `report.html`：可读 HTML 报告。
- `report.md`：Markdown 报告。
- `issues.xlsx`：问题清单表格。
- `summary.json`：结构化摘要。
- `selfcheck_report.md`：交付前自检结果。
- `delivery_pack.zip`：交付包，默认不包含原始 DOCX。

## 隐私设计

- 原始 DOCX 只用于本次本地检查。
- 成功或失败后，本地 Web 会按订单策略清理上传原文。
- 报告、元数据和日志不保存论文全文。
- 交付包不打包原始 DOCX。
- 不接入第三方 AI，不默认联网传输文档。

更多说明见 [docs/privacy-design.md](docs/privacy-design.md)。

## 截图

公开仓库不内置真实客户文档截图。截图占位说明见 [docs/screenshots/README.md](docs/screenshots/README.md)。如需展示，请使用虚构 DOCX 或 demo 数据生成，不要使用真实论文。

## 测试

```powershell
python scripts/check_repository_safety.py
python -m unittest discover -s tests -v
$env:PYTHONPYCACHEPREFIX = Join-Path $env:TEMP "thesis_doctor_pycache"
python -m compileall src tests scripts
```

如果安装了开发依赖，也可以运行：

```powershell
python -m pytest
python -m ruff check .
```

## 开源说明

本仓库只应包含源代码、测试、规则样例和公开文档。不要提交：

- 真实论文、参考格式原件或客户材料。
- `private_inputs/`、`local_runs/`、`output/`、历史交付包。
- 真实 `report.html`、`issues.xlsx`、`metadata.json`、任务日志或支付事件。
- 密钥、证书、Cookie、支付配置、真实个人身份信息。

## License

MIT License. See [LICENSE](LICENSE).
