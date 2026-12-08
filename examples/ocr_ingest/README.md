# 扫描 PDF 使用示例

`scanned-manual.pdf` 是本仓库原创的两页纯图像扫描件，内容为虚构的 Northwind Filtration 维护说明。第 1 页介绍日常检查，第 2 页注明更换滤芯的零件编号为 **RF-2084**。每页都保存为位图，答案需要通过 OCR 识别。

## 安装本地 OCR

在运行工作台的电脑上安装 Tesseract OCR 及其英文语言数据。

### Debian 或 Ubuntu

```sh
sudo apt update
sudo apt install tesseract-ocr tesseract-ocr-eng
```

### 使用 Homebrew 的 macOS

```sh
brew install tesseract
```

### Windows

安装 Tesseract OCR，将 `tesseract.exe` 所在目录加入 `PATH`，并安装英文 `eng` 语言数据。

在工作台环境中安装可选的 Python OCR 软件包。在仓库根目录运行：

```sh
uv sync --extra ocr
```

使用 pip 时，在仓库根目录运行 `python -m pip install '.[ocr]'`。OCR 可选依赖包括 `pytesseract`、`pypdfium2` 和 Pillow；Tesseract 仍需单独安装为本机系统程序。

启动应用前检查依赖是否可用：

```sh
tesseract --version
tesseract --list-langs
```

语言列表应包含 `eng`。

## 在工作台导入并提问

在仓库根目录指定数据库路径，并在同一终端启动工作台。保留这个环境变量，可让命令行和浏览器使用同一资料集数据库。

```sh
export LOCAL_RAG_DB="$PWD/.ocr-demo.sqlite3"
uv run rag-workbench serve
```

Windows PowerShell 使用：

```powershell
$env:LOCAL_RAG_DB = Join-Path (Get-Location) '.ocr-demo.sqlite3'
uv run rag-workbench serve
```

打开 <http://127.0.0.1:8000>，按以下步骤操作：

1. 在“新建资料集”中创建 `ocr-demo`，然后选中它。
2. 在文件路径输入框中填写 `examples/ocr_ingest/scanned-manual.pdf` 的绝对路径。
3. 勾选“使用本地 OCR 识别扫描版 PDF 页面”，点击“导入文件”。
4. 等待导入进度完成，确认 PDF 出现在文档列表中。
5. 提问“更换滤芯的零件编号是什么？”。也可用原文语言提问：`What is the replacement filter part number?`
6. 打开第 2 页的引用，核对该页及识别文本。若 OCR 引擎返回了词语坐标，对应区域会高亮显示。

答案为 **RF-2084**，第 1 页则是日常检查说明。工作台在本机检索和展示依据；生成模型回答需要配置可用的模型接口。

## 从命令行导入

保持相同的 `LOCAL_RAG_DB`，无需打开浏览器即可索引样例：

```sh
uv run python -m rag_workbench.ocr_ingest ingest examples/ocr_ingest/scanned-manual.pdf --collection ocr-demo
```

命令将索引进度写入标准错误输出，将 JSON 导入摘要写入标准输出。使用同一数据库路径启动 `uv run rag-workbench serve` 后，即可在工作台查看资料集并打开页码引用。

可用系统 Poppler 工具确认样例只有图像：`pdftotext examples/ocr_ingest/scanned-manual.pdf -` 不会提取出文字，而 `pdfimages -list examples/ocr_ingest/scanned-manual.pdf` 会显示每页各有一张图像。
