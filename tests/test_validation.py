from conflict_research.validation import validate_record_shape


def valid_record():
    return {
        "record_id": "x", "source_id": "src", "publisher": "Publisher",
        "retrieved_at": "2026-12-08T10:00:00Z",
        "document_type": "structured_event", "rights": {}, "claims": [],
        "geography": {"country": "Example", "precision": "country"},
    }


def test_broad_geography_passes():
    assert validate_record_shape(valid_record()) == []


def test_precise_coordinates_are_rejected():
    record = valid_record()
    record["latitude"] = 1.0
    assert any("prohibited" in error for error in validate_record_shape(record))
