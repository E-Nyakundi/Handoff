import pytest

from app.core.errors import ValidationError
from app.core.models import DEFAULT_PROTOCOL, Protocol
from app.protocol.generator import generate_protocol_document


def test_generates_document_for_default_protocol():
    doc = generate_protocol_document()
    assert doc.startswith("# Handoff Protocol v1.0")


def test_generates_document_for_explicit_protocol_instance():
    doc = generate_protocol_document(DEFAULT_PROTOCOL)
    assert "v1.0" in doc


def test_document_is_deterministic():
    first = generate_protocol_document()
    second = generate_protocol_document()
    assert first == second


def test_document_covers_source_identity():
    doc = generate_protocol_document()
    assert "source_id" in doc or "source ID" in doc.lower()
    assert "relative_path" in doc


def test_document_covers_repository_boundaries():
    doc = generate_protocol_document()
    assert "boundaries must be preserved" in doc.lower() or "repository boundaries" in doc.lower()


def test_document_covers_excluded_generated_files():
    doc = generate_protocol_document()
    assert "generated" in doc.lower()


def test_document_covers_deleted_files_must_be_explicit():
    doc = generate_protocol_document()
    assert "explicitly represented" in doc.lower()


def test_document_covers_response_structure():
    doc = generate_protocol_document()
    assert "response structure" in doc.lower()


def test_document_never_mentions_absolute_local_paths():
    # The protocol document is shipped inside every package and must not
    # leak or imply anything about local machine paths (§9/§21) — it
    # talks only in terms of source IDs and relative paths.
    doc = generate_protocol_document()
    assert "C:\\" not in doc
    assert "/home/" not in doc
    assert "/Users/" not in doc


def test_rejects_unknown_protocol_name():
    with pytest.raises(ValidationError):
        generate_protocol_document(Protocol(name="something-else", version="1.0"))


def test_rejects_unsupported_protocol_version():
    with pytest.raises(ValidationError):
        generate_protocol_document(Protocol(name="handoff", version="99.0"))


def test_uses_custom_description_when_provided():
    custom = Protocol(name="handoff", version="1.0", description="A custom description.")
    doc = generate_protocol_document(custom)
    assert "A custom description." in doc


def test_falls_back_to_default_description_when_blank():
    blank = Protocol(name="handoff", version="1.0", description="")
    doc = generate_protocol_document(blank)
    assert DEFAULT_PROTOCOL.description in doc
