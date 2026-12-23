"""Taldau answering a regional index with an empty tree is an outage, not a change of the index
(2026-12-23: seven datasets flagged as structural changes; an hour later the same calls answered
in full)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fetchers import taldau_dims  # noqa: E402

DS = {"id": "T", "index_id": "701159", "measure_id": "1", "frequency": "monthly", "item_pos": 1,
      "dic_ids": "67,1450", "terms": "741880,1", "national_only": True,
      "items": [{"code": "ACTIVE", "term": "1", "name": "Действующие"}]}
NATIONAL = [{"id": "741880", "text": "РК", "leaf": "true", "y122025": "100"}]


@pytest.fixture(autouse=True)
def _no_disk(monkeypatch):
    monkeypatch.setattr(taldau_dims, "EMPTY_ANSWER_PAUSE", 0)
    monkeypatch.setattr(taldau_dims.raw_store, "save_raw_bytes", lambda *a, **k: Path("x"))
    monkeypatch.setattr(taldau_dims.raw_store, "write_download_manifest", lambda *a, **k: None)


def _answers(monkeypatch, answers):
    calls = []

    def fake_post(ds, terms, parent="", pos="0", term="741880"):
        calls.append(terms)
        return answers[min(len(calls), len(answers)) - 1]
    monkeypatch.setattr(taldau_dims, "_post", fake_post)
    return calls


def test_an_empty_answer_is_asked_again(monkeypatch):
    calls = _answers(monkeypatch, [[], NATIONAL])
    recs, info = taldau_dims.fetch_regional(DS)
    assert len(calls) == 2 and [r["value"] for r in recs] == [100] and not info["warnings"]


def test_empty_answers_after_the_retries_are_an_outage_not_a_structural_change(monkeypatch):
    calls = _answers(monkeypatch, [[]])
    with pytest.raises(RuntimeError, match="empty tree"):
        taldau_dims.fetch_regional(DS)
    assert len(calls) == 1 + taldau_dims.EMPTY_ANSWER_RETRIES


def test_a_tree_without_the_national_node_is_still_a_structural_change(monkeypatch):
    _answers(monkeypatch, [[{"id": "999", "text": "другой узел", "leaf": "true"}]])
    with pytest.raises(taldau_dims.validation.StructuralChangeError):
        taldau_dims.fetch_regional(DS)
