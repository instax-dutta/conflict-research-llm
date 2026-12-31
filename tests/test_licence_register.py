import csv
import pathlib

REGISTER = pathlib.Path(__file__).parents[1] / "manifests" / "licenses.csv"
ALLOWED = {"approved", "pending", "excluded", "metadata_only", "permission_required"}


def rows():
    with REGISTER.open(newline="") as handle:
        return list(csv.DictReader(handle))


def test_every_row_has_twelve_fields():
    """A missing placeholder shifts status into the wrong column and hides it."""
    with REGISTER.open(newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        assert len(header) == 12
        for line_no, row in enumerate(reader, start=2):
            assert len(row) == 12, f"line {line_no} has {len(row)} fields"


def test_every_status_is_recognised():
    for row in rows():
        assert row["status"] in ALLOWED, row


def test_approved_rows_allow_training_and_name_a_licence():
    for row in rows():
        if row["status"] == "approved":
            assert row["training_allowed"] == "true", row
            assert row["licence_name"] and row["licence_name"] != "PENDING", row


def test_every_source_in_the_register_is_unique_per_resource():
    seen = {(r["source_id"], r["resource_id"]) for r in rows()}
    assert len(seen) == len(rows())
