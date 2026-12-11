"""OTP flow coverage: demo mode, validation, persistence, expiry, cooldown,
database failures and the real-SMS path with a mocked 2Factor provider.

No test here ever performs a real HTTP call to 2Factor.
"""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import OperationalError

from app.core.config import settings
from app.db.database import SessionLocal
from app.db.models import OTPRecord
from app.services.otp_service import DB_ERROR_MESSAGE


def _latest_record(phone: str):
    db = SessionLocal()
    try:
        return (
            db.query(OTPRecord)
            .filter(OTPRecord.phone == phone)
            .order_by(OTPRecord.created_at.desc())
            .first()
        )
    finally:
        db.close()


def _send(client, phone: str):
    return client.post("/api/v1/auth/send-otp", json={"phone": phone})


# ── 1. valid Indian mobile number in demo mode ───────────────────────────────


def test_demo_mode_accepts_valid_indian_mobile(client):
    resp = _send(client, "9000010001")
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["demo_mode"] is True
    assert data["demo_otp"] == settings.DEMO_OTP
    assert data.get("error_code") is None


@pytest.mark.parametrize(
    "phone",
    [
        "+919000010003",
        "919000010004",
        "09000010005",
        "900001 0006",
        "900001-0007",
    ],
)
def test_send_otp_accepts_common_input_formats(client, phone):
    resp = _send(client, phone)
    assert resp.status_code == 200
    assert resp.json()["success"] is True


# ── 2. invalid mobile numbers ────────────────────────────────────────────────


@pytest.mark.parametrize(
    "phone",
    ["123", "", "1234567890", "987654321", "98765432100", "abcdefghij", "0000000000"],
)
def test_send_otp_rejects_invalid_numbers(client, phone):
    resp = _send(client, phone)
    assert resp.status_code == 400
    data = resp.json()
    assert data["detail"]["error_code"] == "INVALID_PHONE_NUMBER"


def test_invalid_phone_is_also_rejected_on_verify(client):
    resp = client.post(
        "/api/v1/auth/verify-otp", json={"phone": "1234567890", "otp": "123456"}
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["error_code"] == "INVALID_PHONE_NUMBER"


# ── 3. generation + persistence ──────────────────────────────────────────────


def test_otp_is_generated_and_persisted(client):
    phone = "9000010008"
    resp = _send(client, phone)
    assert resp.status_code == 200

    record = _latest_record(phone)
    assert record is not None, "OTP row was not written to the database"
    assert record.otp_code == settings.DEMO_OTP
    assert record.is_used is False
    assert record.attempts == 0

    now = datetime.now(timezone.utc)
    expires = record.expires_at.replace(tzinfo=timezone.utc)
    expected = now + timedelta(seconds=settings.OTP_EXPIRY_SECONDS)
    assert abs((expires - expected).total_seconds()) < 30


def test_demo_otp_matches_persisted_record(client):
    phone = "9000010009"
    data = _send(client, phone).json()
    assert data["demo_otp"] == _latest_record(phone).otp_code


# ── 4 & 5. verification ──────────────────────────────────────────────────────


def test_verify_with_correct_otp(client):
    phone = "9000010010"
    _send(client, phone)
    resp = client.post(
        "/api/v1/auth/verify-otp", json={"phone": phone, "otp": settings.DEMO_OTP}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["access_token"]
    assert data["farmer_id"] is not None

    record = _latest_record(phone)
    assert record.is_used is True


def test_verify_with_incorrect_otp(client):
    phone = "9000010011"
    _send(client, phone)
    resp = client.post(
        "/api/v1/auth/verify-otp", json={"phone": phone, "otp": "000000"}
    )
    assert resp.status_code == 401
    assert resp.json()["detail"]["error_code"] == "INVALID_OTP"
    assert _latest_record(phone).attempts == 1


def test_verify_with_malformed_otp(client):
    phone = "9000010012"
    _send(client, phone)
    resp = client.post(
        "/api/v1/auth/verify-otp", json={"phone": phone, "otp": "12ab56"}
    )
    assert resp.status_code == 401
    assert resp.json()["detail"]["error_code"] == "INVALID_OTP"


# ── 6. expiry ────────────────────────────────────────────────────────────────


def test_expired_otp_is_rejected(client):
    phone = "9000010013"
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        db.add(
            OTPRecord(
                phone=phone,
                otp_code=settings.DEMO_OTP,
                created_at=now - timedelta(seconds=900),
                expires_at=now - timedelta(seconds=600),
                is_used=False,
                attempts=0,
            )
        )
        db.commit()
    finally:
        db.close()

    resp = client.post(
        "/api/v1/auth/verify-otp", json={"phone": phone, "otp": settings.DEMO_OTP}
    )
    assert resp.status_code == 401
    assert resp.json()["detail"]["error_code"] == "OTP_EXPIRED"


def test_otp_max_attempts_is_enforced(client):
    phone = "9000010014"
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        db.add(
            OTPRecord(
                phone=phone,
                otp_code=settings.DEMO_OTP,
                created_at=now,
                expires_at=now + timedelta(seconds=300),
                is_used=False,
                attempts=5,
            )
        )
        db.commit()
    finally:
        db.close()

    resp = client.post(
        "/api/v1/auth/verify-otp", json={"phone": phone, "otp": settings.DEMO_OTP}
    )
    assert resp.status_code == 429
    assert resp.json()["detail"]["error_code"] == "OTP_MAX_ATTEMPTS"


# ── 7. resend cooldown ───────────────────────────────────────────────────────


def test_second_send_within_cooldown_is_rate_limited(client):
    phone = "9000010015"
    assert _send(client, phone).status_code == 200

    resp = _send(client, phone)
    assert resp.status_code == 429
    data = resp.json()
    assert data["detail"]["error_code"] == "OTP_RATE_LIMITED"
    assert str(settings.OTP_RESEND_COOLDOWN_SECONDS) in data["detail"]["message"]


def test_resend_endpoint_enforces_the_same_cooldown(client):
    phone = "9000010016"
    assert _send(client, phone).status_code == 200

    resp = client.post("/api/v1/auth/resend-otp", json={"phone": phone})
    assert resp.status_code == 429
    assert resp.json()["detail"]["error_code"] == "OTP_RATE_LIMITED"


def test_rate_limit_message_does_not_leak_the_otp(client):
    phone = "9000010017"
    _send(client, phone)
    body = _send(client, phone).text
    assert settings.DEMO_OTP not in body


# ── 8. database failure ──────────────────────────────────────────────────────


def test_database_failure_returns_otp_database_error(client, monkeypatch):
    def _boom(self):
        raise OperationalError("INSERT", {}, Exception("connection refused"))

    monkeypatch.setattr("sqlalchemy.orm.Session.commit", _boom)

    resp = _send(client, "9000010018")
    assert resp.status_code == 500
    data = resp.json()
    assert data["detail"]["error_code"] == "OTP_DATABASE_ERROR"
    assert data["detail"]["message"] == DB_ERROR_MESSAGE
    # No driver text, SQL or connection string may reach the client.
    assert "connection refused" not in resp.text
    assert "INSERT" not in resp.text
    assert "sqlite" not in resp.text.lower()


def test_database_failure_on_verify_returns_coded_error(client, monkeypatch):
    phone = "9000010019"
    _send(client, phone)

    def _boom(self):
        raise OperationalError("UPDATE", {}, Exception("connection refused"))

    monkeypatch.setattr("sqlalchemy.orm.Session.commit", _boom)

    resp = client.post(
        "/api/v1/auth/verify-otp", json={"phone": phone, "otp": settings.DEMO_OTP}
    )
    assert resp.status_code == 500
    assert resp.json()["detail"]["error_code"] == "OTP_DATABASE_ERROR"


# ── 9. real SMS mode with a mocked 2Factor response ──────────────────────────


class _FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


@pytest.fixture
def mocked_twofactor(monkeypatch):
    """Route every 2Factor call to an in-memory fake. No network, no SMS."""
    import app.services.twofactor_otp as twofactor

    calls = []

    def fake_get(url, timeout=None):
        calls.append(url)
        if "/SMS/VERIFY/" in url:
            return _FakeResponse({"Status": "Success", "Details": "OTP Matched"})
        return _FakeResponse({"Status": "Success", "Details": "unit-session-0001"})

    monkeypatch.setattr(twofactor.httpx, "get", fake_get)
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "TWOFACTOR_API_KEY", "unit-test-key-not-real")
    monkeypatch.setattr(settings, "TWOFACTOR_SMS_TEMPLATE", "")
    return calls


def test_real_sms_mode_sends_through_twofactor(client, mocked_twofactor):
    phone = "9000010020"
    resp = _send(client, phone)
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["demo_mode"] is False
    # demo_otp must never be exposed outside demo mode
    assert data.get("demo_otp") is None
    assert "unit-test-key-not-real" not in resp.text

    assert len(mocked_twofactor) == 1, "expected exactly one provider call"

    record = _latest_record(phone)
    assert record.otp_code.startswith("2f:"), "provider session id must be stored"
    assert "unit-session-0001" in record.otp_code


def test_real_sms_mode_verifies_through_twofactor(client, mocked_twofactor):
    phone = "9000010021"
    _send(client, phone)
    resp = client.post(
        "/api/v1/auth/verify-otp", json={"phone": phone, "otp": "654321"}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["access_token"]
    assert any("/SMS/VERIFY/" in url for url in mocked_twofactor)


def test_real_sms_mode_without_api_key_is_not_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "TWOFACTOR_API_KEY", "")

    resp = _send(client, "9000010022")
    assert resp.status_code == 503
    data = resp.json()
    assert data["detail"]["error_code"] == "OTP_PROVIDER_NOT_CONFIGURED"
