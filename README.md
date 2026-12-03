# Local RAG Workbench

Local RAG turns a folder of PDFs, Markdown, and text files into a searchable collection with answers linked to the passages they use. Documents and the SQLite collection stay on your machine unless you configure a remote model endpoint.

## Quickstart

Install [uv](https://docs.astral.sh/uv/) and Python 3.10 or newer, then install the project from a checkout:

```sh
uv tool install .
local-rag serve --demo
```

Open <http://127.0.0.1:8000>. The demo collection includes a trail guide and a garden handbook. Use **Import** to add a folder or file, wait for ingestion to finish, then search or ask a question. Search results and answers link to the source passage. PDF citations include a page number, Markdown citations include headings, and plain-text citations include line numbers.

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

## Optional model endpoint

Configure an OpenAI-compatible endpoint or Ollama's OpenAI-compatible API to generate answers. For Ollama, start Ollama and pull a model first, then set:

```sh
export LOCAL_RAG_BASE_URL=http://127.0.0.1:11434/v1
export LOCAL_RAG_MODEL=llama3.2
```

For an authenticated OpenAI-compatible service, also set `LOCAL_RAG_API_KEY`. The equivalent `OPENAI_BASE_URL`, `OPENAI_MODEL`, and `OPENAI_API_KEY` variables are accepted. A response from a configured model is labeled **LLM answer** and includes links to its cited passages. Without a configured endpoint, the app remains useful in extractive mode.

## Verify

Run the concise ingestion/citation tests and the CLI-to-browser smoke workflow:

```sh
uv run pytest -q
uv run python scripts/smoke_workflow.py
uv build
```

The smoke workflow launches `local-rag serve --demo`, imports a temporary local document through the browser API, searches and asks about it, and opens the cited passage URL.
