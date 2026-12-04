# Scanned PDF walkthrough

`scanned-manual.pdf` is a self-authored, two-page image-only scan. It has a fictional Northwind Filtration maintenance note. Page 1 describes routine checks. Page 2 says the replacement filter part number is **RF-2084**. Each page is stored as a raster image, so the answer comes from OCR.

## Install local OCR

Install Tesseract OCR and its English language data on the computer that runs the workbench.

### Debian or Ubuntu

```sh
sudo apt update
sudo apt install tesseract-ocr tesseract-ocr-eng
```

### macOS with Homebrew

```sh
brew install tesseract
```

### Windows

Install Tesseract OCR and make sure its `tesseract.exe` directory is on `PATH`. Include the English `eng` language data.

Install the optional Python OCR packages in the workbench environment. From the repository root, run:

```sh
uv sync --extra ocr
```

With pip, run `python -m pip install '.[ocr]'` from the repository root. The OCR extra installs `pytesseract`, `pypdfium2`, and Pillow. Install Tesseract separately as a local system application.

Check that both dependencies are available before starting the app:

```sh
tesseract --version
tesseract --list-langs
```

The language list should include `eng`.

## Import and ask in the workspace

From the repository root, choose a database path and start the workspace in the same shell. Keeping this path in the environment makes the CLI and browser use the same collection database.

```sh
export LOCAL_RAG_DB="$PWD/.ocr-demo.sqlite3"
uv run rag-workbench serve
```

On Windows PowerShell, use:

```powershell
$env:LOCAL_RAG_DB = Join-Path (Get-Location) '.ocr-demo.sqlite3'
uv run rag-workbench serve
```

Open <http://127.0.0.1:8000> and follow these steps.

1. Create a collection named `ocr-demo` in the collection controls, then select it.
2. Enter the absolute path to `examples/ocr_ingest/scanned-manual.pdf` in the **Add documents** path field.
3. Enable **Recognize scanned PDF pages with local OCR**, then choose **Import files**.
4. Wait for the import progress message to finish and for the PDF to appear in the indexed sources list.
5. Ask **What is the replacement filter part number?**
6. Open the **Page 2** citation. It opens page 2 with its recognized text. OCR word regions are highlighted when the OCR engine returned their coordinates.

The answer is **RF-2084**. Page 1 covers routine checks. The workspace retrieves and displays evidence locally. A model endpoint is optional for generated answers.

## Import from the command line

With the same `LOCAL_RAG_DB` value, index the sample without using the browser:

```sh
uv run python -m rag_workbench.ocr_ingest ingest examples/ocr_ingest/scanned-manual.pdf --collection ocr-demo
```

The command prints indexing progress to stderr and a JSON import summary to stdout. Start `uv run rag-workbench serve` with the same database path to inspect the collection and open its page citation in the workspace.

To confirm the example is image-only with system Poppler tools, `pdftotext examples/ocr_ingest/scanned-manual.pdf -` produces no extracted words, while `pdfimages -list examples/ocr_ingest/scanned-manual.pdf` shows one image on each page.
