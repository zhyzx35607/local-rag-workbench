# 术语表示例资料

`检索与来源定位技术说明.md` 是本项目编写的原创中英混合技术资料，可导入工作台的术语表功能。资料同时包含明确定义句和普通上下文提及，用于检查系统是否保留真实原文依据，并区分资料定义与补充解释。

| 术语 | 原文定义或出现方式 | 术语表中的来源标记 |
| --- | --- | --- |
| RAG（Retrieval-Augmented Generation，检索增强生成） | “RAG（Retrieval-Augmented Generation，检索增强生成）是指先从资料中检索相关证据，再将证据交给生成模型组织回答的方法。” | 原文定义 |
| Chunking（文档切分） | “Chunking（文档切分）是把长文档拆成较小文本单元的过程。” | 原文定义 |
| Embedding（向量表示） | “Embedding（向量表示）是把文本映射为可计算相似度的数值向量。” | 原文定义 |
| OCR（Optical Character Recognition，光学字符识别） | “OCR（Optical Character Recognition，光学字符识别）是指从扫描页图像提取文本的过程。” | 原文定义 |
| BM25、Reranker（重排模型）、混合检索 | 正文描述这些词参与召回或排序，但没有逐项给出正式定义句。 | 可以保留术语和摘句，解释应标为用户或模型补充 |

导入示例并启动网页工作台：

```sh
uv run rag-workbench collection create glossary-demo
uv run rag-workbench collection add glossary-demo examples/glossaries
uv run rag-workbench serve
```

在浏览器中选择 `glossary-demo` 资料集，打开“术语表”，选择这份资料并生成候选。保存词条后，可检查定义来源、原文摘句和来源位置，修改解释并重新打开术语表，再导出 Markdown 或 CSV。对于仅在上下文中出现的词语，补充解释不得标为原文定义。
