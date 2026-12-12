from local_rag.storage import Collection
from rag_workbench.conversation_history import (
    append_turn,
    create_session,
    delete_session,
    get_session,
    list_sessions,
    rename_session,
)


def test_conversation_history_persists_turn_snapshots_and_scopes_by_collection(tmp_path):
    database_path = tmp_path / "knowledge.sqlite3"
    database = Collection(database_path)
    database.create_collection("research")
    default_session = create_session(database, "  默认对话  ")
    research = database.for_collection("research")
    research_session = create_session(research, "研究")

    sources = [{"id": 7, "url": "/source/7?collection=research", "metadata": {"page": 2}}]
    appended = append_turn(
        research,
        research_session["id"],
        "  原始问题  ",
        "原始回答",
        sources,
        mode="  hybrid  ",
    )
    sources[0]["metadata"]["page"] = 99

    assert appended["turns"][0]["sources"] == [
        {"id": 7, "url": "/source/7?collection=research", "metadata": {"page": 2}}
    ]
    assert appended["turns"][0]["question"] == "  原始问题  "
    assert appended["turns"][0]["mode"] == "  hybrid  "
    assert [item["collection"] for item in list_sessions(database)] == ["research", "default"]
    assert list_sessions(database, "research")[0]["recent_question"] == "  原始问题  "
    assert get_session(database, research_session["id"]) is None

    restored = get_session(Collection(database_path, "research"), research_session["id"])
    assert restored["turns"][0]["answer"] == "原始回答"
    renamed = rename_session(research, research_session["id"], "新标题")
    assert renamed["title"] == "新标题"
    assert renamed["turns"] == restored["turns"]
    assert rename_session(research, -1, "不存在") is None
    assert append_turn(research, -1, "q", "a", []) is None

    assert delete_session(research, research_session["id"])
    assert not delete_session(research, research_session["id"])
    assert get_session(research, research_session["id"]) is None
    assert get_session(database, default_session["id"])["turns"] == []
