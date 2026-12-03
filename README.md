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

For CLI evidence filters, add `--file`, `--type`, `--after`, or `--before` to `ask`, for example:

```sh
rag-workbench ask demo "What are the refund rules?" --file refund-policy.md --type md --after 2025-01-01 --format json
```

Open <http://127.0.0.1:8000> after starting the server. The browser workspace lets you create and rename collections, import local files or folders, follow indexing progress, and remove individual documents. Choose a collection before asking; narrow citations by file name, file type, or modification date. Evidence links open the cited passage with its page, heading, or line location.

For development, run the same commands through uv:

```sh
uv sync
uv run rag-workbench collection list
uv run rag-workbench serve
```

The default database is stored under `~/.local/share/local-rag/`. Set `LOCAL_RAG_DB` to use another SQLite file, for example a temporary database while testing.

## Answer modes

By default, answers use offline extractive search. The result is labeled **Extractive answer** and does not call or imply an LLM response. To use an OpenAI-compatible endpoint or Ollama, configure:

```sh
export LOCAL_RAG_BASE_URL=http://127.0.0.1:11434/v1
export LOCAL_RAG_MODEL=llama3.2
```

For an authenticated service, also set `LOCAL_RAG_API_KEY`. The equivalent `OPENAI_BASE_URL`, `OPENAI_MODEL`, and `OPENAI_API_KEY` variables are accepted. Configured model answers include links to their cited passages.

## Verify

Run the focused tests and temporary-folder collection smoke workflow:

```sh
uv run pytest -q
uv run python scripts/smoke_workflow.py
```

The smoke workflow creates a temporary folder and database, imports a document, asks with collection and source filters, updates and reindexes the document, removes it, and checks the resulting citations.
