# 文件夹导入恢复验收

验收日期：2026-12-21。实跑基线为 `07feb606dbef4d03f132d4a85e1526ca3df31aad` 加本次工作区修改；以下结论只覆盖已经执行的本地验证，不代表最终提交的远端 CI 已全部通过。

## 复现方法

在仓库根目录运行；Debian 或 Ubuntu 首次使用时先安装 OCR 与浏览器依赖：

```sh
sudo apt-get update
sudo apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-chi-sim
uv sync --dev --extra ocr
uv run --no-sync playwright install --with-deps chromium
uv run --no-sync python scripts/smoke_rag_folder_import_recovery.py
```

新入口仅调用现有 `scripts/smoke_folder_import.py` 的 `main()`，不复制验收实现、不跳过或放宽断言。CI 保留原命令 `uv run --no-sync python scripts/smoke_folder_import.py`；本次两条命令均已在本地完成相同的真实浏览器流程。

脚本启动真实 Uvicorn 工作台和 Playwright Chromium，使用独立临时资料与 SQLite 数据库，不写入已有知识库。运行时移除模型服务配置，检查实际返回的 `extractive` 模式；本次验证的是离线检索与引用，不是外部模型生成质量。

## 已验证的流程

- 通过网页正式上传入口导入中文 `会议室使用须知.md`，提问会议室预约时限，打开“两小时”引用并核对原文。
- 通过网页文件夹选择器预览五个文件，检查相对路径、类型、大小和状态，覆盖中文嵌套路径 `手册/scanned-manual.pdf`。
- 实际导入中文 Markdown、英文 TXT 和扫描 PDF；不支持的 CSV 被跳过，损坏 PDF 单独失败，其他文件继续完成。页面汇总为 `导入完成 · 成功 3 个 · 跳过 1 个 · 失败 1 个`。
- 导入前设置旧资料范围及文件、类型、日期、标签筛选；点击“进入知识库问答”后，检查范围为 `当前范围：整个知识库 · 共 4 份资料`，旧筛选全部清空，再对三份新资料逐一提问。
- 实际打开来源原文，核对来源链接、资料集、段落标识和完整摘录；扫描手册另检查第 2 页及替换零件号 `RF-2084`。
- 检查连续追问、新会话清空与空历史请求、扫描竞态及切换资料集后的隔离；最终浏览器错误记录为 `[]`。

## 历史失败与修复边界

候选历史故障为运行 `#236`、提交 `1bef0288d307d91543d520d75f7ccb2f2ab02765`。**尚未取得该次 GitHub Actions 的原始 job 日志，不能据此认定历史 CI 的唯一根因。**

已在上述历史提交的独立源码快照中运行真实文件夹导入流程，本地退出码为 1。上传、目录预览及逐文件导入完成后，旧冒烟脚本在范围摘要断言处失败：

```text
AssertionError: Locator expected to have text '整个知识库 · 共 4 份资料'
Actual value: 当前范围：整个知识库 · 共 4 份资料
```

这证明旧脚本的期望文案与该快照实际页面不一致，不证明文件导入或索引失败。当前基线 `07feb606dbef4d03f132d4a85e1526ca3df31aad` 已把这一精确断言同步为 `当前范围：整个知识库 · 共 4 份资料`；本次不重复修改已串行合入的选中文档功能、范围入口或 CI 工作流，也不把已有修复计作新修复。

## 实跑产物

完整运行日志首行给出 `folder-import-smoke-*` 临时目录。该目录已生成以下证据；JSON 保留实际请求与响应，截图来自真实页面，不使用模拟结果替代：

- `folder-preview.json`、`folder-preview.png`：递归预览的五个文件及初始状态。
- `folder-results.json`、`folder-results.png`：三成功、一跳过、一失败的逐文件结果。
- `uploaded-meeting-room.json`、`new-document-1.json` 至 `new-document-3.json` 及对应的 `-answer.png`、`-citation.png`：上传和导入后的提问、答案与引用原文。
- `followup-1.json` 至 `followup-3.json`、`conversation-history.png`、`new-conversation.png`、`after-reset.json`：连续追问与新会话隔离。
- `browser-errors.json`、`uvicorn.log`：浏览器错误监测及真实服务日志。

原始输出可能含本机临时绝对路径；对外归档时应脱敏，且不提交运行数据库、缓存或模型配置。未附入仓库的临时产物不能替代可供他人查验的附件。

## CI 结论

本地真实文件夹导入和新入口验收均通过；候选历史故障的文案不一致也已本地复现。历史原始日志、最终提交 SHA 对应的远端检查结果及分支保护要求仍须独立核验；在这些证据补齐前，不宣称“CI 全绿”或“已完成最终提交验收”。
