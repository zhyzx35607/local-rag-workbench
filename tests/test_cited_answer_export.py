import re

from fastapi.testclient import TestClient

from local_rag.web import create_app


def test_cited_answer_export_binds_citations_to_matching_verified_sources(tmp_path):
    client = TestClient(create_app(tmp_path / "collection.sqlite3"))
    headers = {"Content-Type": "text/markdown; charset=utf-8"}
    documents = {
        "furniture-policy.md": "Furniture return policy: couches may be returned within 30 calendar days.",
        "camera-policy.md": "Camera return policy: cameras may be returned within 14 calendar days.",
    }
    for filename, content in documents.items():
        response = client.post(
            f"/api/upload?filename={filename}&collection=default&ocr=false",
            content=f"# {filename.removesuffix('.md')}\n\n{content}\n".encode(),
            headers=headers,
        )
        response.raise_for_status()

    question = "How many days do the furniture and camera return policies allow?"
    answer_response = client.post(
        "/api/ask", json={"question": question, "collection": "default"}
    )
    answer_response.raise_for_status()
    retrieved_sources = answer_response.json()["sources"]
    furniture = next(
        source for source in retrieved_sources if "30 calendar days" in source["excerpt"]
    )
    camera = next(
        source for source in retrieved_sources if "14 calendar days" in source["excerpt"]
    )

    # The source array is deliberately in a different order from the answer's citations.
    payload = {
        "question": question,
        "collection": "default",
        "mode": "llm",
        "answer": (
            "Cameras may be returned within 14 calendar days [2]. "
            "Furniture may be returned within 30 calendar days [9]."
        ),
        "sources": [
            {**furniture, "citation_number": 9},
            {**camera, "citation_number": 2},
        ],
    }

    preview_response = client.post("/api/answer-preview", json=payload)
    preview_response.raise_for_status()
    preview = preview_response.json()["markdown"]

    export_response = client.post("/api/answer-export", json=payload)
    export_response.raise_for_status()
    exported = export_response.content.decode("utf-8")

    assert export_response.headers["content-disposition"].endswith(
        'filename="answer-note.md"'
    )
    assert exported == preview
    assert payload["answer"].replace("[2]", "[2](<") not in exported
    assert f"[2](<http://testserver/source/{camera['id']}?collection=default>)" in exported
    assert f"[9](<http://testserver/source/{furniture['id']}?collection=default>)" in exported

    entries = {
        int(number): (title, url, excerpt)
        for number, title, url, excerpt in re.findall(
            r"(?m)^\[(\d+)\] \[([^\]]+)\]\(<([^>]+)>\).*\n\n> ([^\n]+)$",
            exported,
        )
    }
    assert entries[2] == (
        camera["title"],
        f"http://testserver/source/{camera['id']}?collection=default",
        "Camera return policy: cameras may be returned within 14 calendar days.",
    )
    assert entries[9] == (
        furniture["title"],
        f"http://testserver/source/{furniture['id']}?collection=default",
        "Furniture return policy: couches may be returned within 30 calendar days.",
    )

    for number, source in ((2, camera), (9, furniture)):
        source_url = f"/source/{source['id']}?collection=default"
        source_page = client.get(source_url)
        source_page.raise_for_status()
        assert source["excerpt"] in source_page.text
        assert entries[number][2].removeprefix("> ") == source["excerpt"]
