import pytest

from conflict_research.ingestion.pipeline import ADAPTERS, gather


def test_disabled_source_is_denied():
    with pytest.raises(PermissionError):
        gather("ucdp", {"sources": {"ucdp": {"enabled": False, "rights_status": "approved"}}})


def test_unapproved_rights_is_denied():
    with pytest.raises(PermissionError):
        gather("ucdp", {"sources": {"ucdp": {"enabled": True, "rights_status": "pending"}}})


def test_approved_source_writes_snapshot_and_provenance(tmp_path, monkeypatch):
    monkeypatch.setitem(ADAPTERS, "ucdp", lambda **_: {"rows": 1})
    config = {"sources": {"ucdp": {"enabled": True, "rights_status": "approved"}}}
    out = gather("ucdp", config, out_dir=tmp_path)
    assert out.exists()
    provenance = tmp_path / "provenance.jsonl"
    assert provenance.exists()
    assert '"source_id": "ucdp"' in provenance.read_text(encoding="utf-8")
