from fastapi.testclient import TestClient

from local_rag.web import create_app


def test_uploaded_documents_keep_tags_and_limit_answer_sources(tmp_path):
    database = tmp_path / "knowledge.sqlite3"
    client = TestClient(create_app(database))
    documents = {
        "contract.txt": (
            "The Acme contract requires 45 days of notice before termination.",
            ["合同"],
        ),
        "product.txt": ("The Acme product warranty lasts 24 months.", ["产品"]),
        "meeting.txt": (
            "The Acme project meeting set the launch deadline to 18 September.",
            ["会议"],
        ),
    }

    ids = {}
    for filename, (content, _tags) in documents.items():
        uploaded = client.post(
            f"/api/upload?filename={filename}&ocr=false",
            content=content.encode(),
            headers={"Content-Type": "text/plain; charset=utf-8"},
        )
        uploaded.raise_for_status()
        document = next(
            item for item in client.get("/api/documents").json()["documents"]
            if item["title"] == filename
        )
        ids[filename] = document["id"]

    bulk = client.patch(
        "/api/documents/tags/batch",
        json={"document_ids": [ids["contract.txt"], ids["product.txt"]], "tags": ["项目"]},
    )
    bulk.raise_for_status()
    for filename, (_, tags) in documents.items():
        if filename in {"contract.txt", "product.txt"}:
            tags = [*tags, "项目"]
        tagged = client.patch(f"/api/documents/{ids[filename]}/tags", json={"tags": tags})
        tagged.raise_for_status()

    # Reopen the actual SQLite store to prove tags are durable across app restarts.
    client = TestClient(create_app(database))
    assert set(client.get("/api/document-tags").json()["tags"]) == {
        "合同", "产品", "会议", "项目"
    }

    removed = client.patch(
        f"/api/documents/{ids['contract.txt']}/tags", json={"tags": ["合同"]}
    )
    removed.raise_for_status()
    assert removed.json()["document"]["tags"] == ["合同"]

    search = client.get(
        "/api/search",
        params=[("q", "Acme"), ("document_tags", "合同"), ("document_tags", "会议")],
    )
    search.raise_for_status()
    assert {item["title"] for item in search.json()["results"]} == {
        "contract.txt", "meeting.txt"
    }

    for tag, question, expected in (
        ("合同", "How many days of notice are required before contract termination?", "contract.txt"),
        ("产品", "How long does the Acme product warranty last?", "product.txt"),
        ("会议", "When is the Acme project launch deadline?", "meeting.txt"),
    ):
        answer = client.post(
            "/api/ask", json={"question": question, "document_tags": [tag]}
        )
        answer.raise_for_status()
        sources = answer.json()["sources"]
        assert sources
        assert {source["title"] for source in sources} == {expected}

    combined = client.post(
        "/api/ask",
        json={
            "question": "What project deadline and contract termination notice are mentioned?",
            "document_tags": ["合同", "会议"],
        },
    )
    combined.raise_for_status()
    assert {source["title"] for source in combined.json()["sources"]} == {
        "contract.txt", "meeting.txt"
    }

