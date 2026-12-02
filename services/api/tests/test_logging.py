from app.core.logging import redact_sensitive


def test_sensitive_keys_are_redacted() -> None:
    event = {
        "event": "user_created",
        "email": "pessoa@example.com",
        "Phone": "+55 11 99999-0000",
        "password": "x",
        "user_id": "123",
    }
    out = redact_sensitive(None, "info", event)
    assert out["email"] == "[REDACTED]"
    assert out["Phone"] == "[REDACTED]"
    assert out["password"] == "[REDACTED]"
    assert out["user_id"] == "123"
