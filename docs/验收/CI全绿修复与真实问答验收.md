# CI 全绿修复与真实问答验收

验收日期：2026-12-15（UTC）。以下两笔功能提交均来自本分支，提交 ID 使用完整 40 位 SHA。

## 提交与完整差异

1. `19e1639cfe2a68802882ed204a785697056ef6cf`，父提交 `a2f0dc4d5af4c6de3e1fea5a7a394af0ecbb3328`。完整补丁可由下列命令直接从 Git 对象取回：

   ```sh
   git diff --no-ext-diff --binary --full-index --find-renames a2f0dc4d5af4c6de3e1fea5a7a394af0ecbb3328 19e1639cfe2a68802882ed204a785697056ef6cf
   ```

   文件差异：`local_rag/ingest.py` 保留 Markdown 段落原始换行，以真实空行和正文行计算引用起始行；长段落切块则把剥除的前导空白计入 offset。`tests/test_ingest.py` 新增四项针对有标题/无标题/仅标题前空行及长块 overlap 的定位断言。`scripts/smoke_folder_import.py` 在真实浏览器上传会议室资料后新增提问，并在打开引用时核对来源 URL、资料集、passage id、完整原文。`README.md` 补充中文资料导入及引用回跳的运行方法。以上修改分别修正错误来源行号、锁定回归条件，并使原来只覆盖文件夹导入的流程也验证上传后真实问答和原文回跳。

2. `c76a3bfbea791bc992e8fd9587f395fe577bc3e9`，父提交 `19e1639cfe2a68802882ed204a785697056ef6cf`。完整补丁可由下列命令直接从 Git 对象取回：

   ```sh
   git diff --no-ext-diff --binary --full-index --find-renames 19e1639cfe2a68802882ed204a785697056ef6cf c76a3bfbea791bc992e8fd9587f395fe577bc3e9
   ```

   文件差异：`scripts/smoke-answer-export.py`、`scripts/smoke_answer_card_export.py`、`scripts/smoke_citations_export.py`、`scripts/smoke_answer_share.py` 各将唯一的期望出处位置从 `line 4` 改为 `line 5`。示例 `examples/answer_export/退款须知.md` 第 5 行才是退款正文，第 4 行为空；修正解析器后，继续断言 `line 4` 会让四个导出流程都检查错误位置，故需同步修正期望值。四个脚本中的来源、链接、资料集、答案摘录、完整原文及下载/预览断言均保留，未删除、跳过或放宽任何断言。`README.md` 补充兼容冒烟命令。过期的 `examples/answer_export/冒烟记录.md` 曾记录错误的 `line 4` 及本机并未配置的 `$DESENSITIZE_CHECK` 结果，因此改为调度说明，不再把旧结果冒充本次通过记录。

## 修复前复现与失败日志

在修复前提交 `a2f0dc4d5af4c6de3e1fea5a7a394af0ecbb3328`，示例正文实际在第 5 行，但解析器给出 `line 4`；在第一笔修复提交 `19e1639cfe2a68802882ed204a785697056ef6cf`，解析器已给出 `line 5`。本地复现记录（只省略了临时工作目录前缀）：

```text
=== 修复前提交 ===
a2f0dc4d5af4c6de3e1fea5a7a394af0ecbb3328
=== 样例文件行号 ===
1 # 退款须知
2
3 ## 申请期限
4
5 未拆封商品自购买之日起 30 天内可申请退款。退货前请保留订单号并联系客服。
=== 修复前解析定位 ===
Heading: 退款须知 › 申请期限 · line 4
=== 修复后解析定位（19e1639）===
Heading: 退款须知 › 申请期限 · line 5
```

在失败提交 `19e1639cfe2a68802882ed204a785697056ef6cf` 上，以旧版四个导出冒烟脚本逐一运行，均退出码 1。完整异常输出如下；栈中的临时 worktree 根目录已统一替换为 `<修复前worktree>`，其余异常与断言信息保留：

```text
=== uv run --no-sync python scripts/smoke-answer-export.py ===
Traceback (most recent call last):
  File "<修复前worktree>/scripts/smoke-answer-export.py", line 196, in <module>
    raise SystemExit(main())
  File "<修复前worktree>/scripts/smoke-answer-export.py", line 142, in main
    assert source_entry, "答案卡没有将资料位置链接到预期出处"
AssertionError: 答案卡没有将资料位置链接到预期出处
exit=1

=== uv run --no-sync python scripts/smoke_answer_card_export.py ===
Traceback (most recent call last):
  File "<修复前worktree>/scripts/smoke_answer_card_export.py", line 258, in <module>
    raise SystemExit(main())
  File "<修复前worktree>/scripts/smoke_answer_card_export.py", line 209, in main
    assert source_entry, "答案卡没有将资料位置链接到预期出处"
AssertionError: 答案卡没有将资料位置链接到预期出处
exit=1

=== uv run --no-sync python scripts/smoke_citations_export.py ===
Traceback (most recent call last):
  File "<修复前worktree>/scripts/smoke_citations_export.py", line 255, in <module>
    raise SystemExit(main())
  File "<修复前worktree>/scripts/smoke_citations_export.py", line 198, in main
    assert matching_source, f"页面没有显示预期文件名、位置和摘录：{sources}"
AssertionError: 页面没有显示预期文件名、位置和摘录：[{'title': '退款须知.md', 'location': 'Heading: 退款须知 › 申请期限 · line 5', 'excerpt': '未拆封商品自购买之日起 30 天内可申请退款。退货前请保留订单号并联系客服。'}, {'title': '退款须知.md', 'location': 'Heading: 退款须知 › 退货运费 · line 9', 'excerpt': '因质量问题退货，由商家承担退货运费；其他退货由购买人承担运费。'}]
exit=1

=== uv run --no-sync python scripts/smoke_answer_share.py ===
Traceback (most recent call last):
  File "<修复前worktree>/scripts/smoke_answer_share.py", line 247, in <module>
    raise SystemExit(main())
  File "<修复前worktree>/scripts/smoke_answer_share.py", line 142, in main
    assert LOCATION in preview_html and source_url in preview_html
AssertionError
exit=1
```

修复前复现与上述失败日志互相对应：页面和导出结果已经提供正文真实位置 `line 5`，旧冒烟断言却要求空白行 `line 4`，导致错误失败；这不是放宽测试或隐藏导出缺陷。修复前原始日志也保存在本机 `/tmp/local-rag-ci-recovery-20261215/baseline-smoke-*.log`。

## 脱敏实跑记录

以下是本地应用与真实浏览器 UI 的端到端冒烟，使用仓库测试资料和独立临时数据库，不发送用户资料或外部模型请求；记录仅保留资料名、问题、答案、位置和摘录，不含用户数据或密钥。

- 导入 `会议室使用须知.md`：在应用网页上传后提问“会议室单次预约最长可以预约多久？”，得到“两小时”；打开引用核对来源文件、`Heading: 会议室使用须知 › 预约 · line 5`、引用摘录及原文全文一致。
- 导入 `退款须知.md`：通过网页文件夹选择及导入后提问“未拆封商品最晚可以在购买后多少天申请退款？”，得到“30 天”；打开引用核对来源、`Heading: 退款须知 › 申请期限 · line 5`、引用摘录和原文一致。
- 限定资料范围：浏览器将允许来源限定为 `差旅报销制度_2025版.md`，询问国内公务出差住宿报销上限，回答依据为“500 元”，引用属于限定文件；改为无关资料后显示未命中，未混入差旅来源。
- 主验收脚本还核对了两轮追问/新会话隔离、逐文件导入结果；以上浏览器打开引用检查了来源 URL、资料集和 passage id。对应工作流步骤为 `smoke_folder_import.py` 与 `smoke_document_scope.py`。

“未改代码”的旧状态描述不准确：Git 中 `19e1639` 确实修改了生产实现 `local_rag/ingest.py`，新增 `tests/test_ingest.py`，并修改 `scripts/smoke_folder_import.py` 和 README；`c76a3bf` 又修改四个导出冒烟脚本及两份文档。旧描述与提交树冲突，应以完整提交对象和工作流实跑为准。旧导出记录里的 `line 4` 和 `$DESENSITIZE_CHECK` 通过说法亦非本次实跑证据，已从该记录撤下。

## CI 与密钥检查

必需检查以 `.github/workflows/ci.yml` 为准，按 YAML 中的顺序原样执行全部步骤，包括构建、wheel 安装、`pytest`、Ruff、`scripts/check_secrets.py`、Chromium 安装及其后全部浏览器/CLI/OCR/音频冒烟。完整逐条命令输出在最终本地验收后保存在 `/tmp/local-rag-ci-recovery-20261215/final-<40位提交SHA>/`；目录中的清单记录被测 `HEAD`、每步退出码及汇总状态，以确保结果不与被测提交混淆。密钥/脱敏检查只报告工作流实际执行的 `scripts/check_secrets.py`；本环境没有配置独立的 `DESENSITIZE_CHECK`，不声称执行过该外部检查。
