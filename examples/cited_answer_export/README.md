# 带引用答案导出脱敏示例

本目录提供 Markdown 答案卡的静态脱敏样例。文件内容只用于说明导出后的排版和引用关系，问题、回答、知识库空间、来源名称、页码、位置和摘录均为虚构占位，不对应任何真实人员、组织或资料。样例也没有真实的来源链接，因此打开文件不会访问本地工作台。

## 样例文件

| 文件 | 场景 | 可核对内容 |
| --- | --- | --- |
| [`单来源.md`](单来源.md) | 正常答案，回答引用一份资料 | 回答中的 `[1]` 与下方唯一的原文摘录和出处对应 |
| [`多来源.md`](多来源.md) | 正常答案，回答引用多份资料 | `[1]`、`[2]` 分别对应不同来源，引用编号和摘录不会混用 |
| [`无可用引用.md`](无可用引用.md) | 没有可附原文出处的回答 | “原文摘录与出处”部分显示“本条回答未附原文出处。”，且不生成引用编号 |

三个文件都遵循工作台导出的结构：先写知识库空间、问题和回答，再写“原文摘录与出处”。带引用的回答在正文中保留引用编号，来源条目包含来源名称、位置（以及有页码时的页码）和原文摘录。

## 查看静态样例

在仓库根目录执行以下命令即可直接查看文件，不需要启动工作台或配置模型服务：

```sh
sed -n '1,200p' examples/cited_answer_export/单来源.md
sed -n '1,240p' examples/cited_answer_export/多来源.md
sed -n '1,200p' examples/cited_answer_export/无可用引用.md
```

也可以用任意 Markdown 编辑器打开这些文件。静态样例不是检索输入，不能通过它们恢复真实资料或生成新的答案。

## 生成实际答案卡

需要验证真实导出流程时，可在仓库根目录使用附带的退款须知资料建立一个隔离的资料集。以下命令会在 `$TMPDIR` 下创建并在退出时清理临时目录：

```sh
demo_dir="$(mktemp -d "${TMPDIR:-/tmp}/cited-answer-export-demo.XXXXXX")"
export LOCAL_RAG_DB="$demo_dir/collection.sqlite3"
trap 'if [ -n "${server_pid:-}" ]; then kill "$server_pid" 2>/dev/null || true; fi; rm -rf "$demo_dir"' EXIT
uv run rag-workbench collection create cited-answer-export-demo
uv run rag-workbench collection add cited-answer-export-demo examples/answer_export/退款须知.md
uv run rag-workbench serve --no-browser >"$demo_dir/server.log" 2>&1 &
server_pid=$!
```

服务会在后台运行。保持当前终端打开即可在浏览器中完成操作，并继续执行下面的命令行导出命令。退出该终端时会停止服务并清理临时目录。

打开 <http://127.0.0.1:8000> 后，选择 `cited-answer-export-demo`，提问“未拆封商品购买后多少天内可以申请退款？”，在回答下方依次点击“预览 Markdown 答案卡”和“下载 Markdown 答案卡”。预览和下载内容应包含问题、回答、引用编号、来源位置和原文摘录。没有可用引用的回答应显示“本条回答未附原文出处。”。

也可以通过命令行保存和导出问答结果：

```sh
uv run rag-workbench ask "未拆封商品购买后多少天内可以申请退款？" \
  --collection cited-answer-export-demo --format json > "$demo_dir/answer.json"
uv run rag-workbench answer-export "$demo_dir/answer.json" --out "$demo_dir/answer-note.md"
```

命令行导出的 `answer-note.md` 与网页预览使用同一 Markdown 结构。需要自动检查带引用和无引用两种结果时，可运行：

```sh
uv run python scripts/smoke_cited_answer_export.py
```

冒烟脚本使用仓库中的 `examples/answer_export/退款须知.md` 和临时数据库，不会修改默认资料库；它还会在空资料集上验证无引用答案卡。
