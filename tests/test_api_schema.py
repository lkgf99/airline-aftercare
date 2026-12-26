"""Application schema construction only. No HTTP requests, server or page checks."""
from aftercare.api import create_app


def test_api_schema_builds_in_isolated_directory(tmp_path):
    app = create_app(tmp_path / "schema.sqlite3")
    schema = app.openapi()
    assert "/api/chat" in schema["paths"]
    assert "/api/confirmations" in schema["paths"]
    assert "/api/operations" in schema["paths"]
    assert "fault" not in str(schema["components"]["schemas"]["ExecuteInput"])
    assert "confirmed" not in schema["components"]["schemas"]["ExecuteInput"]["properties"]
