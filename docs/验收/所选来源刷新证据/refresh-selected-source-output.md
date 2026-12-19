# 所选来源刷新真实浏览器验收记录

- 资料均为本次生成的合成 Markdown 文件。
- 执行命令：`uv run --no-sync python scripts/smoke_refresh_selected_source.py`。
- 相关回归测试：`uv run --no-sync pytest -q tests/test_refresh_selected_source.py`，8 项通过；完整结果见 `regression-tests.log`。

- 启动真实 FastAPI/Uvicorn 应用并使用隔离的临时 SQLite 数据库。
- 真实应用状态接口返回 HTTP 200。
- 已创建隔离资料集“所选来源刷新冒烟验证”。
- 网页本地路径导入成功：设备手册.md。
- 网页本地路径导入成功：锅炉手册.md。
- 初始索引核对通过：旧标记与邻居标记分别只命中各自资料。
- 修改后刷新核对通过：新标记可检索、旧标记已移除、邻居标记仍可检索，两个资料 ID 保持不变。
- 同一来源再次刷新核对通过：资料 ID、片段数和新标记检索结果均稳定，没有增加重复资料。
- 缺失源文件刷新返回明确的业务错误；之前已索引的新标记仍可检索，未索引的第三标记不存在。
- 来源预览核对通过：text_origin 为 index，命中内容保留上次成功刷新的文本。
- 浏览器来源预览核对通过：缺失原文时显示索引快照标识及保留的命中段落。
- 浏览器诊断核对通过：没有 console.error、页面异常或 HTTP 5xx。
- 所选来源刷新冒烟验证完成。

## 验收产物

- `smoke-run.log`：冒烟脚本完整标准输出及脱敏后的产物目录。
- `uvicorn-sanitized.log`：真实应用请求和启动日志，已脱敏本地路径。
- `browser-diagnostics.json`：浏览器 console、页面异常和 HTTP 错误汇总。
- `regression-tests.log`：所选来源刷新回归测试完整结果。
- `refresh-success.png`：刷新成功后新旧标记和邻居来源检索页面。
- `refresh-missing-source-failure.png`：源文件缺失时保留旧索引的失败提示页面。
- `refresh-index-snapshot-preview.png`：源文件缺失后的索引快照来源预览页面。
