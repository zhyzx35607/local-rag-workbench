# Local RAG Workbench

Local RAG turns local PDFs, Markdown, and text files into named searchable collections. Answers link to the passages they use. Documents and the SQLite database stay on your machine unless you configure a remote model endpoint.

## Quickstart

Install [uv](https://docs.astral.sh/uv/) and Python 3.10 or newer, then install the CLI:

```sh
uv tool install .
rag-workbench collection add demo ./examples/docs
rag-workbench ask demo "What are the refund rules?" --format json
rag-workbench serve
```

The first command creates `demo` and indexes the example refund policy. Repeating `collection add` checks for changed files and reindexes only those documents. Import a different folder the same way. Use `collection remove demo path/to/file.md` to remove one document, and `collection list`, `rename`, or `delete` to manage collections. Supported files are PDF, Markdown, and plain text.

Limit evidence by filename, extension, or file modification date when asking:

```sh
rag-workbench ask demo "What are the refund rules?" --file refund-policy.md --type md --after 2025-01-01 --before 2025-12-31 --format json
```

In the browser workspace, select a collection, import local files, and use the collection and source filters beside the question. The file list shows indexing progress and provides a remove action; citations remain links to the matching source passages.

## Explore spreadsheet tables

Open **Tables** in the workspace to import a CSV or XLSX file into the selected collection. Choose a worksheet, browse its rows, filter records, and calculate counts, sums, averages, or grouped totals. Each result links to its source rows and referenced cells, and the visible result can be downloaded as CSV.

Run the same exact calculations from the CLI:

```sh
rag-workbench table-query examples/table_explorer/expenses.xlsx --sheet Expenses --operation sum --metric Amount --filter Category=Travel
rag-workbench table-query examples/table_explorer/sales.xlsx --sheet Sales --operation sum --metric Revenue --group-by Region --out sales-by-region.csv
```

Use `--operation rows` to export filtered records, and repeat `--filter` to combine conditions. Filters accept comparisons such as `Amount>=100` and blank-cell checks such as `Category is blank`. `examples/table_explorer/` includes expense and sales workbooks with multiple worksheets. Run `uv run python scripts/smoke-table-explorer.py` to verify CLI calculations, collection import, filtering, grouped totals, source-cell navigation, and CSV downloads.

The workspace also lets you choose two indexed documents, enter a question, and select **Compare**. Each side retrieves evidence only from its selected document. Citations open the source passage, and **Download Markdown** saves the comparison. When a model endpoint is configured, the workspace can include a synthesis with citations from both documents. Without a configured model, it presents the evidence side by side and identifies an empty evidence side.

## Build a source-linked study deck

Choose **Create study deck** in the workspace, select the documents to study, enter a topic, and generate a deck using the configured model endpoint. Edit or delete cards, then practice with answer reveal and known/again tracking. Each answer links to its supporting passage. Saved decks reopen from the deck list without generation. The CLI supports the same workflow:

```sh
rag-workbench study create --collection demo --source refund-policy.md --topic "refund eligibility and timing" --count 8
rag-workbench study practice DECK_ID --collection demo
rag-workbench study export DECK_ID --collection demo --format tsv --out refund-cards.tsv
rag-workbench study export DECK_ID --collection demo --format markdown --out refund-cards.md
```

Repeat `--source` to include multiple documents. The Anki TSV uses UTF-8 and has a question and answer column. Answers include passage links, and deleted cards do not appear in exports. `examples/study_cards/water_cycle.md` is a small source-document example. Run `uv run python scripts/smoke-study-cards.py` to exercise ingestion, deck persistence, editing, practice, source navigation, and export.

Pass `--require-configured-model` to fail instead of falling back to the local compatibility endpoint when verifying a configured generation service.

## Scanned PDFs

Install local Tesseract with English language data and the project's OCR extra to recognize scanned pages. Enable **Recognize scanned pages with local OCR** in the import form. Progress appears while files are processed, and citations open the scanned page with recognized text and OCR word-region highlighting when coordinates are available. Embedded PDF text stays usable, and OCR fills pages without text.

For platform-specific installation commands and a browser walkthrough using the self-authored two-page image-only sample, see [the scanned PDF guide](examples/ocr_ingest/README.md). OCR can also be run from the command line:

```sh
uv run python -m rag_workbench.ocr_ingest ingest examples/ocr_ingest/scanned-manual.pdf --collection ocr-demo
```

The answer retrieval and page citation work without a configured model endpoint. Configure the same OpenAI-compatible model endpoint described below if you want a generated answer.

Run the local upload-to-citation smoke workflow with `uv run --extra ocr python scripts/smoke_ocr_workflow.py`.

## Ask about local recordings

Install the optional local transcription engine with `uv sync --extra audio` (or `python -m pip install '.[audio]'` from a checkout). The first import downloads the selected faster-whisper model for local use. WAV, MP3, M4A, FLAC, and OGG recordings are supported.

If you installed the workbench with `uv tool install .`, run `uv tool install . --with 'faster-whisper>=1.1,<2' --force` from the checkout to add the audio extra to that tool environment.

Import a recording into a named collection from the installed command or the main workbench CLI:

```sh
rag-workbench-audio-import ./meeting.m4a --collection meetings --model base.en
# equivalent:
rag-workbench audio-import ./meeting.m4a --collection meetings --model base.en
```

The browser workspace has an **Audio** option in the collection importer. It transcribes locally with the model named by `LOCAL_RAG_AUDIO_MODEL` (default `base.en`). Use a model name such as `tiny.en` to download another model, or set `LOCAL_RAG_AUDIO_MODEL=/path/to/installed/model` to reuse a faster-whisper model already on disk. The CLI accepts the same model name or path with `--model`.

Ask the collection as usual. Audio evidence links open the transcript reader at the cited segment; transcript timestamps and the original recording are kept in the local collection database and on disk:

```sh
rag-workbench ask meetings "What decisions were made?" --format json
```

`examples/audio_ingest/pacific-ocean.wav` is a short CC0 speech fixture. Run `python scripts/smoke-audio-ingest.py` after installing the optional extra and a local model to exercise the installed importer, retrieval, live web app, citation, seeking, and audio playback endpoint.

For development, run the CLI through uv without installing a tool:

```sh
uv sync
uv run rag-workbench collection list
uv run rag-workbench serve
```

The default database is stored under `~/.local/share/local-rag/`. Set `LOCAL_RAG_DB` to use another SQLite file, for example a temporary database while testing.

## Answer modes

```sh
uv run local-rag import ./samples/field-notes.md
uv run local-rag search "where is the water station?"
uv run local-rag ask "Where is the water station?"
```

Compare the bundled policy examples from the terminal. List the collection first to find each document ID, then pass both IDs and a question to `compare`:

```sh
uv run local-rag import ./samples/cancellation-policy-2024.md
uv run local-rag import ./samples/cancellation-policy-2025.md
uv run local-rag documents
uv run local-rag compare DOCUMENT_A_ID DOCUMENT_B_ID "What cancellation fee applies before departure?" --markdown cancellation-comparison.md
```

Replace `DOCUMENT_A_ID` and `DOCUMENT_B_ID` with the IDs shown by `local-rag documents`.

The comparison retrieves passages independently for each document. It includes filenames, section references, and source links. `--evidence-only` skips model synthesis while preserving the evidence comparison and Markdown export.

## Export a cited answer

In the browser workspace, choose **Export as Markdown** beneath the answer to download a note with its cited source titles, passage links, and excerpts. From the CLI, save an answer as JSON and export that saved session later:

```sh
rag-workbench import samples/cancellation-policy-2025.md
rag-workbench ask "How many days before departure can customers cancel without a fee?" --format json > answer-session.json
rag-workbench answer-export answer-session.json --out return-note.md
```

The Markdown note preserves the source citation URLs from the answer. For a session JSON file containing an `answers` list, use `--answer 2` to export its second answer. Run `uv run python scripts/smoke-answer-export.py` to check the CLI export and open its source link against a local knowledge base.

## Batch answers

Run a JSON or YAML question set against a named collection. A directory passed to --collection is imported into a managed collection named after the directory. Each run and its citations are saved in the same SQLite database as the collection.

    uv run batch-answers run examples/batch_answers/questions.yaml \
      --collection examples/batch_answers/demo --offline \
      --export /tmp/batch-answers.html

The answer pack marks questions without relevant evidence as unanswered. Exports support .md, .csv, and .html. Markdown and HTML link directly to local source files, with PDF page links where available. To reopen or update a saved run, use batch-answers list --collection demo, batch-answers rerun RUN_ID QUESTION_NUMBER --collection demo, or batch-answers export RUN_ID --collection demo --format html --out answers.html.

Run the end-to-end smoke command to execute the CLI with a temporary database and open its HTML report:

    uv run python scripts/smoke_batch_answers.py

The browser workspace has a Batch answers view. Choose a collection, upload a .yaml, .yml, or .json question set, then inspect saved runs, rerun an individual question, or download Markdown, CSV, and HTML.

## Cancellation policy walkthrough

Run the walkthrough to import the two sample policies, compare their changed cancellation clause, open each source citation, and export a Markdown comparison:

```sh
uv run python scripts/compare_walkthrough.py --open
```

The walkthrough opens the source citations when `--open` is supplied. It writes the Markdown export to a temporary file by default and prints its path. Pass `--download ./cancellation-comparison.md` to choose a persistent destination in the workspace.

## Optional model endpoint

Configure an OpenAI-compatible endpoint or Ollama's OpenAI-compatible API to generate answers. For Ollama, start Ollama and pull a model first, then set:

```sh
export LOCAL_RAG_BASE_URL=http://127.0.0.1:11434/v1
export LOCAL_RAG_MODEL=llama3.2
```

For an authenticated service, also set `LOCAL_RAG_API_KEY`. The equivalent `OPENAI_BASE_URL`, `OPENAI_MODEL`, and `OPENAI_API_KEY` variables are accepted. Configured model answers include links to their cited passages.

For hosted OpenAI-compatible providers, set `LOCAL_RAG_MODEL` (or `OPENAI_MODEL`) to a model ID enabled for your account. If you omit it while using an API key, the workbench defaults to `gpt-4o-mini`, which may not be available through every provider.

## Build an evidence-linked FAQ

Create a named collection, import the handbook sample, and build a shareable FAQ:

```sh
uv run rag-workbench collection create faq-demo
uv run rag-workbench collection add faq-demo examples/faq/handbook.md
uv run rag-workbench faq build --collection faq-demo --questions examples/faq/questions.txt --out build/faq.html
```

Open `build/faq.html` directly in a browser; its citations point to supporting passages included in the file, so it works with the workbench stopped. Use `--out build/faq.md` for a Markdown copy. Questions are read one per line, and questions without matching evidence remain marked unanswered.

In the browser workspace, open **FAQ Builder**, select documents from the current collection, enter questions, and build answers beside their passages. Edit, reorder, or remove questions before downloading HTML or Markdown. The browser keeps the FAQ draft for each collection across reloads.

## Verify

Run the focused ingestion, comparison, and citation tests plus the CLI-to-browser smoke workflows:

```sh
uv run pytest -q
uv run python scripts/smoke_workflow.py
uv run python scripts/faq_workflow.py
uv run python scripts/compare_walkthrough.py
uv run python scripts/smoke-study-cards.py
uv build
```

The smoke workflow creates a temporary folder and database, imports a document, asks with collection and source filters, updates and reindexes the document, removes it, and checks the resulting citations.
