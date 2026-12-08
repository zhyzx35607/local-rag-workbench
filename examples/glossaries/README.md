# 术语表示例资料

`检索与来源定位技术说明.md` 是本项目编写的中英混合技术资料，可导入工作台的术语表功能。资料含有正式释义和普通上下文提及，适合检查生成候选时是否准确区分原文明确定义与补充解释。

| 术语 | 正文依据 |
| --- | --- |
| RAG（Retrieval-Augmented Generation，检索增强生成） | “RAG（Retrieval-Augmented Generation，检索增强生成）是指先从资料中检索相关证据，再将证据交给生成模型组织回答的方法。” |
| Embedding（向量表示） | “Embedding（向量表示）是把文本映射为可计算相似度的数值向量。” |
| OCR（Optical Character Recognition，光学字符识别） | “OCR（Optical Character Recognition，光学字符识别）是指从扫描页图像提取文本的过程……” |

资料还在说明召回和排序时提及 `BM25`、`Reranker` 与混合检索。候选可保留这些词，但正文没有逐项给出定义句；术语表不应将模型补充内容标为原文定义。浏览器冒烟脚本会通过每条记录的摘句和来源位置核验原文。

导入示例并启动网页工作台：

```sh
uv run rag-workbench collection create glossary-demo
uv run rag-workbench collection add glossary-demo examples/glossaries
uv run rag-workbench serve
```
