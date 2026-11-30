"""Timing-condition tests for the v4 batch retriever."""

from __future__ import annotations

import json
import sys
import types

from src.retrieval.batch_retriever_v4 import run_batch_retrieval


class _Vector(list):
    def tolist(self):
        return list(self)


class _Embedder:
    def __init__(self):
        self.queries = []

    def encode_queries(self, queries):
        self.queries.extend(queries)
        return [_Vector([0.1, 0.2]) for _ in queries]


class _Collection:
    def __init__(self):
        self.query_count = 0

    def count(self):
        return 1

    def query(self, **_kwargs):
        self.query_count += 1
        return {
            "ids": [["chunk-1"]],
            "metadatas": [[{"document_id": "doc-1"}]],
            "documents": [["text"]],
            "distances": [[0.1]],
        }


def test_warmup_runs_before_full_measurement_without_dropping_questions(
    tmp_path, monkeypatch
):
    questions = tmp_path / "questions.jsonl"
    questions.write_text(
        "".join(
            json.dumps({"query_id": f"q{i}", "query": f"question {i}"}) + "\n"
            for i in range(3)
        ),
        encoding="utf-8",
    )
    collection = _Collection()
    fake_chromadb = types.SimpleNamespace(
        PersistentClient=lambda path: types.SimpleNamespace(
            get_collection=lambda name: collection
        )
    )
    monkeypatch.setitem(sys.modules, "chromadb", fake_chromadb)
    embedder = _Embedder()
    config = {
        "evaluation": {"questions_path": str(questions)},
        "retrieval": {"evaluation_max_k": 5, "warmup_query_count": 2},
        "index": {"distance_metric": "cosine"},
    }
    index_info = {"db_path": str(tmp_path), "collection_name": "test"}

    results = run_batch_retrieval(config, index_info, embedder=embedder)

    assert [row["query_id"] for row in results] == ["q0", "q1", "q2"]
    assert collection.query_count == 5  # 2 warmup + 3 measured queries
    assert embedder.queries == [
        "question 0",
        "question 1",
        "question 0",
        "question 1",
        "question 2",
    ]
