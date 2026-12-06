# 中英混合扫描样例

`双语扫描样例.pdf` 是本仓库自行生成的两页图像文档，没有可提取的文字层，也没有隐藏的预写 OCR 文本。

- 第 1 页为入站记录，包含 `CEDAR-RIVER-318`。
- 第 2 页为归航记录，包含独特英文短语 **LANTERN-QUARTZ-742**，以及用于验证中文检索的“校验短语”。

启动工作台，选择此 PDF 并勾选“识别扫描页面（OCR）”。处理完成后，资料列表应显示 **可搜索 2 / 2 页**。搜索 `LANTERN-QUARTZ-742`，点击结果应打开第 2 页；切换“识别文字”可与原扫描图核对。

安装 OCR 的免费依赖与语言包后，可运行完整验收：

```sh
uv run python scripts/smoke_scanned_pdf.py
```

若需重新生成样例，安装项目 OCR 依赖，并指定支持简体中文的字体：

```sh
python scripts/generate_scanned_pdf.py --font /usr/share/fonts/truetype/wqy/wqy-zenhei.ttc
```

生成器使用 Pillow 把中英文画到图像后写入 PDF，不依赖模型服务。字体路径可以替换成已安装的思源黑体等中文字体。

## 本轮协作记录

甲、乙分别在独立克隆中开展工作，由甲统一集成。
