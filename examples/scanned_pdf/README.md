# 中英混合扫描样例

`双语扫描样例.pdf` 是本仓库自行生成的两页图像文档，没有可提取的文字层，也没有隐藏的预写 OCR 文本。

- 第 1 页为入站记录，包含 `CEDAR-RIVER-318`。
- 第 2 页为归航记录，包含独特中文短语“归航物资请送至青竹仓库。”和英文短语 **LANTERN-QUARTZ-742**。

启动工作台，导入此 PDF 并保持“使用本地 OCR 识别扫描版 PDF 页面”选中。处理完成后，资料列表应显示 **可搜索 2/2 页 · OCR 2 页**。搜索 `归航物资请送至青竹仓库` 或 `LANTERN-QUARTZ-742`，点击结果应打开第 2 页；可核对扫描图与识别结果。

安装 OCR 的免费依赖与语言包后，可运行真实工作台的 OCR、索引、检索、页码引用和原页定位验收：

```sh
uv run python scripts/smoke_scanned_pdf.py
```

默认命令会明确报告模型问答是否完成；要把真实模型问答也列为必须通过的项目，请先配置模型服务，再运行：

```sh
uv run python scripts/smoke_scanned_pdf.py --require-llm
```

可用以下命令核对两页均没有可提取的文字层，输出应为 `[0, 0]`：

```sh
uv run python -c 'from pypdf import PdfReader; print([len((p.extract_text() or "").strip()) for p in PdfReader("examples/scanned_pdf/双语扫描样例.pdf").pages])'
```

若需重新生成样例，安装项目 OCR 依赖和支持简体中文的字体，并指定字体文件：

```sh
sudo apt install fonts-wqy-zenhei
uv run python scripts/generate_scanned_pdf.py --font /usr/share/fonts/truetype/wqy/wqy-zenhei.ttc
```

生成器使用 Pillow 把中英文画到图像后写入 PDF，不依赖模型服务。字体路径可以替换成已安装的思源黑体等中文字体。
