# 来源段落预览真实实跑输出

- 本记录只包含合成验收资料、页面状态和核对结果，不包含用户资料、密钥或绝对路径。
- 执行命令：`uv run --no-sync python scripts/smoke_source_passage_preview.py`。

- 启动真实应用：uvicorn local_rag.web:create_app --factory（仅监听本机）。
- 真实应用已启动：GET /api/status 返回 HTTP 200，默认资料集状态有效。
- 创建隔离资料集：来源段落预览冒烟验证。
- 读取 examples/source_passage_preview/ 中的两份正式中文合成示例：甲方采购政策.md（QINGSONG-731）和 乙方报销政策.md（LANHUA-284）。
- 网页上传成功：甲方采购政策.md；差异标记 QINGSONG-731。
- 网页上传成功：乙方报销政策.md；差异标记 LANHUA-284。
- 资料列表核对通过：网页导入后可见上述两份中文资料。
- 真实检索核对通过：GET /api/search?q=政策 返回两条结果，且每条结果均对应正确来源文档和政策摘录。
- 来源段落 API 核对通过：甲方采购政策.md；前一段=甲方资料的前置背景：青松项目于春季启动，归档编号为 QINGSONG-731。；命中段落=甲方采购政策：签收青松设备前必须核对编号 QINGSONG-731。；后一段=甲方资料的后续说明：青松设备应存放在一号库房。。
- 来源段落 API 核对通过：乙方报销政策.md；前一段=乙方资料的前置背景：兰花团队在秋季完成差旅登记，编号为 LANHUA-284。；命中段落=乙方报销政策：提交兰花差旅票据前必须核对编号 LANHUA-284。；后一段=乙方资料的后续说明：兰花差旅记录由三号窗口归档。。
- 浏览器真实检索核对通过：界面显示两张结果卡，顺序与 API 一致（甲方采购政策.md、乙方报销政策.md）。
- 来源段落预览弹窗核对通过：显示甲方来源文档、已核对命中段落、前一段和后一段；已保存脱敏截图 source-passage-preview.png。
- 真实剪贴板复制核对通过：点击“复制引用”后读取 navigator.clipboard.readText()，逐字核对命中正文、来源标题、位置和来源链接；不混入前后段或乙方资料，已保存 copied-citation.txt。
- 关闭弹窗后状态核对通过：检索词仍为“政策”，结果顺序保留，滚动位置 2422px -> 2422px。
- 真实原文定位核对通过：点击来源卡打开 /source/2?collection=%E6%9D%A5%E6%BA%90%E6%AE%B5%E8%90%BD%E9%A2%84%E8%A7%88%E5%86%92%E7%83%9F%E9%AA%8C%E8%AF%81；新页标题、位置、data-passage-id 和引用片段全部一致，已保存 source-location.png。
- 后续真实检索核对通过：输入 LANHUA-284 后仅命中乙方报销政策.md，结果摘录包含 LANHUA-284。
- 浏览器诊断通过：主页面及原文新页均无 console.error、pageerror、失败请求或 HTTP 4xx/5xx。
- 冒烟验证完成：正式示例网页导入及索引、真实检索、段落展开、相邻上下文、剪贴板复制和原文定位均通过。
- 诊断证据已保存：browser-events.jsonl、脱敏后的 uvicorn stdout/stderr 和合并日志、exception-traceback.txt。
