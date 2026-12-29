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
    monkeypatch.setattr(taldau_dims.dims, "load_processed", lambda ds_id: [])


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


# Eight items, as INVESTMENT_BY_SOURCE_BY_REGION: one missing item is under the 20 % threshold.
DS8 = {**DS, "terms": "741880,1", "items": [{"code": f"I{k}", "term": str(k), "name": f"item {k}"} for k in range(1, 9)]}


def _one_item_fails(monkeypatch, answer):
    def fake_post(ds, terms, parent="", pos="0", term="741880"):
        return answer if terms.endswith(",3") else NATIONAL
    monkeypatch.setattr(taldau_dims, "_post", fake_post)


def test_one_item_of_eight_without_stored_history_is_a_warning(monkeypatch):
    _one_item_fails(monkeypatch, [])
    recs, info = taldau_dims.fetch_regional(DS8)
    assert {r["item_code"] for r in recs} == {f"I{k}" for k in range(1, 9)} - {"I3"}
    assert info["warnings"] == ["no national node (term not in this index any more?): ['I3']"]


def test_an_item_with_stored_history_answered_empty_is_an_outage(monkeypatch):
    """Run 141 (2026-12-28): TOTAL of INVESTMENT_BY_SOURCE_BY_REGION, 462 stored observations lost."""
    _one_item_fails(monkeypatch, [])
    monkeypatch.setattr(taldau_dims.dims, "load_processed", lambda ds_id: [{"item_code": "I3", "date": "2025-12-31", "value": "1"}])
    with pytest.raises(RuntimeError, match=r"empty tree for \['I3'\], which have stored history"):
        taldau_dims.fetch_regional(DS8)


def test_an_item_with_stored_history_gone_from_the_tree_is_a_structural_change(monkeypatch):
    _one_item_fails(monkeypatch, [{"id": "999", "text": "другой узел", "leaf": "true"}])
    monkeypatch.setattr(taldau_dims.dims, "load_processed", lambda ds_id: [{"item_code": "I3", "date": "2025-12-31", "value": "1"}])
    with pytest.raises(taldau_dims.validation.StructuralChangeError, match="which have stored history"):
        taldau_dims.fetch_regional(DS8)


@pytest.mark.cross_source   # data, not code: reported by the run, never blocks its commit (run 143 was lost to a blocking data test)
def test_the_investment_total_is_stored():
    import csv
    path = Path(__file__).resolve().parents[1] / "data" / "processed" / "dims" / "investment_by_source_by_region.csv"
    with path.open(encoding="utf-8") as f:
        total = [r for r in csv.DictReader(f) if r["item_code"] == "TOTAL"]
    assert len(total) >= 462 and {r["date"] for r in total} >= {"2000-12-31", "2025-12-31"}
