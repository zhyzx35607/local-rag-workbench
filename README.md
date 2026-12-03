# Local RAG Workbench

Local RAG turns a folder of PDFs, Markdown, and text files into a searchable collection with answers linked to the passages they use. Documents and the SQLite collection stay on your machine unless you configure a remote model endpoint.

## Quickstart

Install [uv](https://docs.astral.sh/uv/) and Python 3.10 or newer, then install the project from a checkout:

```sh
uv tool install .
local-rag serve --demo
```

Open <http://127.0.0.1:8000>. The demo collection includes a trail guide and a garden handbook. Use **Import** to add a folder or file, wait for ingestion to finish, then search or ask a question. Search results and answers link to the source passage. PDF citations include a page number, Markdown citations include headings, and plain-text citations include line numbers.

The workspace also lets you choose two indexed documents, enter a question, and select **Compare**. Each side retrieves evidence only from its selected document. Citations open the source passage, and **Download Markdown** saves the comparison. When a model endpoint is configured, the workspace can include a synthesis with citations from both documents. Without a configured model, it presents the evidence side by side and identifies an empty evidence side.

For development, run the CLI through uv without installing a tool:

```sh
uv sync
uv run local-rag serve --demo
```

The collection is stored at `~/.local/share/local-rag/collection.sqlite3`. Set `LOCAL_RAG_DB` to use another SQLite file. The default answer mode is offline extractive search, labeled **Extractive answer** in the interface. It quotes relevant document text and does not call or imply an LLM response.

You can also import and search from the terminal:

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

For an authenticated OpenAI-compatible service, also set `LOCAL_RAG_API_KEY`. The equivalent `OPENAI_BASE_URL`, `OPENAI_MODEL`, and `OPENAI_API_KEY` variables are accepted. A response from a configured model is labeled **LLM answer** and includes links to its cited passages. Without a configured endpoint, the app remains useful in extractive mode.

## Verify

Run the focused ingestion, comparison, and citation tests plus the CLI-to-browser smoke workflows:

```sh
uv run pytest -q
uv run python scripts/smoke_workflow.py
uv run python scripts/compare_walkthrough.py
uv build
```

The smoke workflow launches `local-rag serve --demo`, imports a temporary local document through the browser API, searches and asks about it, and opens the cited passage URL.
