import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from fastapi.testclient import TestClient

from local_rag.answer import answer_question
from local_rag.storage import Collection
from rag_workbench.folder_import import import_folder, preview_folder
from local_rag.web import create_app


@pytest.fixture(autouse=True)
def offline_answers(monkeypatch):
    for key in (
        "LOCAL_RAG_BASE_URL", "OPENAI_BASE_URL", "OPENAI_API_BASE",
        "LOCAL_RAG_API_KEY", "OPENAI_API_KEY", "LOCAL_RAG_MODEL", "OPENAI_MODEL",
    ):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def documents(tmp_path):
    folder = tmp_path / "资料"
    nested = folder / "手册"
    nested.mkdir(parents=True)
    (folder / "路线.md").write_text(
        "# Riverside trail\n\nThe Riverside loop is 3.2 miles long.", encoding="utf-8"
    )
    (nested / "开放时间.txt").write_text(
        "The visitor center opens at nine every morning.", encoding="utf-8"
    )
    (folder / "封面.png").write_bytes(b"not a supported document")
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
    })
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 72 720 Td (The emergency contact code is RF-2084.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(folder / "应急.pdf")
    return folder


def test_folder_preview_import_and_answers_use_real_documents(tmp_path, documents):
    database = Collection(tmp_path / "knowledge.sqlite3")
    database.create_collection("步道资料")
    collection = database.for_collection("步道资料")

    preview = preview_folder(documents, collection)
    assert preview["total"] == 4
    assert preview["supported"] == preview["pending"] == 3
    assert {row["path"] for row in preview["files"]} == {
        "路线.md", "手册/开放时间.txt", "应急.pdf", "封面.png",
    }
    assert collection.counts()["documents"] == 0

    result = import_folder(collection, documents)
    assert (result["imported"], result["skipped"], result["failed"]) == (3, 1, 0)
    assert len(result["results"]) == 4
    assert collection.counts() == {"documents": 3, "passages": 3}
    answer = answer_question(collection, "What is the emergency contact code?")
    assert answer["mode"] == "extractive"
    assert "RF-2084" in answer["answer"]
    assert answer["sources"][0]["title"] == "应急.pdf"
    assert answer["sources"][0]["location"] == "Page 1"
    assert answer["sources"][0]["url"].endswith("?collection=%E6%AD%A5%E9%81%93%E8%B5%84%E6%96%99")
    assert database.counts()["documents"] == 0


def test_repeat_changed_and_broken_documents_have_per_file_results(tmp_path, documents):
    collection = Collection(tmp_path / "knowledge.sqlite3")
    import_folder(collection, documents)
    (documents / "路线.md").write_text(
        "# Riverside trail\n\nThe Riverside loop is 5.4 miles long.", encoding="utf-8"
    )
    (documents / "损坏.pdf").write_bytes(b"broken PDF")
    preview = preview_folder(documents, collection)
    statuses = {row["path"]: row["status"] for row in preview["files"]}
    assert statuses["路线.md"] == "update"
    assert statuses["应急.pdf"] == "unchanged"
    assert statuses["封面.png"] == "unsupported"

    result = import_folder(collection, documents)
    assert (result["imported"], result["unchanged"], result["skipped"], result["failed"]) == (1, 2, 3, 1)
    rows = {row["path"]: row for row in result["results"]}
    assert rows["路线.md"]["status"] == "success"
    assert rows["应急.pdf"]["status"] == rows["封面.png"]["status"] == "skipped"
    assert rows["损坏.pdf"]["status"] == "failed"
    assert rows["损坏.pdf"]["reason"]
    assert "5.4 miles" in answer_question(collection, "How long is the Riverside loop?")["answer"]
    assert collection.counts()["documents"] == 3


def test_web_folder_import_answers_and_single_file_import_still_works(tmp_path, documents):
    with TestClient(create_app(tmp_path / "knowledge.sqlite3")) as client:
        collection = "远足资料"
        client.post("/api/collections", json={"name": collection}).raise_for_status()
        preview = client.post(
            "/api/folder-import/preview", json={"path": str(documents), "collection": collection}
        )
        preview.raise_for_status()
        assert preview.json()["supported"] == 3
        selected = [
            row["path"] for row in preview.json()["files"] if row["status"] != "unsupported"
        ]

        imported = client.post(
            "/api/folder-import/import",
            json={"path": str(documents), "collection": collection, "files": selected},
        )
        imported.raise_for_status()
        assert imported.json()["imported"] == 3
        assert len(imported.json()["results"]) == 3
        answer = client.post(
            "/api/ask", json={"question": "What is the emergency contact code?", "collection": collection}
        )
        answer.raise_for_status()
        assert "RF-2084" in answer.json()["answer"]
        assert answer.json()["mode"] == "extractive"
        citation = answer.json()["sources"][0]
        documents_response = client.get("/api/documents", params={"collection": collection})
        documents_response.raise_for_status()
        emergency_document = next(
            document
            for document in documents_response.json()["documents"]
            if document["title"] == "应急.pdf"
        )
        assert citation["document_id"] == emergency_document["id"]
        assert citation["id"] == emergency_document["source_id"]
        assert citation["excerpt"] == "The emergency contact code is RF-2084."
        source_page = client.get(citation["url"])
        assert source_page.status_code == 200
        assert "The emergency contact code is RF-2084." in source_page.text

        uploaded = client.post(
            "/api/folder-import/upload",
            data={"collection": collection, "folder_name": "上传资料", "ocr": "false"},
            files=[(
                "files",
                ("上传资料/说明.txt", "The fallback word is MOONSTONE-52.".encode(), "text/plain"),
            )],
        )
        uploaded.raise_for_status()
        assert uploaded.json()["imported"] == 1
        assert uploaded.json()["results"][0]["path"] == "说明.txt"
        uploaded_answer = client.post(
            "/api/ask", json={"question": "What is the fallback word?", "collection": collection}
        )
        uploaded_answer.raise_for_status()
        assert "MOONSTONE-52" in uploaded_answer.json()["answer"]

        single = tmp_path / "single.txt"
        single.write_text("The backup key is LANTERN-73.", encoding="utf-8")
        single_import = client.post(
            "/api/import", json={"path": str(single), "collection": collection}
        )
        single_import.raise_for_status()
        assert single_import.json()["imported"] == 1
        single_answer = client.post(
            "/api/ask", json={"question": "What is the backup key?", "collection": collection}
        )
        single_answer.raise_for_status()
        assert "LANTERN-73" in single_answer.json()["answer"]


def test_generic_api_import_directory_does_not_remove_missing_documents(tmp_path):
    database_path = tmp_path / "knowledge.sqlite3"
    folder = tmp_path / "library"
    folder.mkdir()
    source = folder / "retired.txt"
    source.write_text("The retainedmarker belongs to the imported directory.", encoding="utf-8")

    with TestClient(create_app(database_path)) as client:
        imported = client.post("/api/import", json={"path": str(folder)})
        imported.raise_for_status()
        assert imported.json()["imported"] == 1

        source.unlink()
        repeated = client.post("/api/import", json={"path": str(folder)})
        repeated.raise_for_status()
        assert repeated.json()["removed"] == 0

    assert Collection(database_path).search("retainedmarker")


def test_web_directory_sync_removes_deleted_documents(tmp_path):
    database_path = tmp_path / "knowledge.sqlite3"
    folder = tmp_path / "library"
    folder.mkdir()
    retired = folder / "retired.txt"
    retired.write_text("The retiredapimarker is no longer current.", encoding="utf-8")

    with TestClient(create_app(database_path)) as client:
        initial = client.post("/api/directory-sync", json={"path": str(folder)})
        initial.raise_for_status()
        assert (initial.json()["added"], initial.json()["deleted"]) == (1, 0)

        retired.unlink()
        (folder / "current.txt").write_text(
            "The currentapimarker is now indexed.", encoding="utf-8"
        )
        updated = client.post("/api/directory-sync", json={"path": str(folder)})
        updated.raise_for_status()

    result = updated.json()
    assert (result["added"], result["deleted"], result["imported"], result["removed"]) == (
        1,
        1,
        1,
        1,
    )
    assert Collection(database_path).search("retiredapimarker") == []
    assert Collection(database_path).search("currentapimarker")
