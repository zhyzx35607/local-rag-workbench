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

The workspace also lets you choose two indexed documents, enter a question, and select **Compare**. Each side retrieves evidence only from its selected document. Citations open the source passage, and **Download Markdown** saves the comparison. When a model endpoint is configured, the workspace can include a synthesis with citations from both documents. Without a configured model, it presents the evidence side by side and identifies an empty evidence side.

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
uv build
```

The smoke workflow creates a temporary folder and database, imports a document, asks with collection and source filters, updates and reindexes the document, removes it, and checks the resulting citations.
