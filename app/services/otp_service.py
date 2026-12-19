import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import OTP_EXPIRY_MINUTES, OTP_MAX_ATTEMPTS
from app.database import DBConnectionWrapper, utc_now_str
from app.services.email_service import send_email


def _hash_value(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def create_and_send_otp(
    conn: DBConnectionWrapper,
    *,
    email: str,
    purpose: str = "otp_verification",
) -> dict[str, Any]:
    conn.execute(
        "UPDATE email_otp SET is_used = 1 WHERE email = ? AND purpose = ? AND is_used = 0",
        (email, purpose),
    )

    otp_code = f"{secrets.randbelow(900000) + 100000}"
    otp_hash = _hash_value(otp_code)
    now_dt = datetime.now(timezone.utc)
    expires_dt = now_dt + timedelta(minutes=OTP_EXPIRY_MINUTES)
    expires_str = expires_dt.strftime("%Y-%m-%d %H:%M:%S")

    cur = conn.execute(
        """
        INSERT INTO email_otp
            (email, purpose, otp_hash, attempts, max_attempts, is_used, expires_at)
        VALUES (?, ?, ?, 0, ?, 0, ?)
        """,
        (email, purpose, otp_hash, OTP_MAX_ATTEMPTS, expires_str),
    )

    email_result = send_email(
        conn,
        recipient=email,
        template_key="otp_verification",
        variables={
            "otp": otp_code,
            "expiry_minutes": OTP_EXPIRY_MINUTES,
            "purpose": purpose,
        },
        email_type="otp",
        metadata={"otp_id": cur.lastrowid, "purpose": purpose},
    )

    response: dict[str, Any] = {
        "otp_id": cur.lastrowid,
        "email": email,
        "purpose": purpose,
        "expires_at": expires_str,
        "email_status": email_result["status"],
        "delivery_mode": email_result["delivery_mode"],
    }
    if email_result["delivery_mode"] == "local-log":
        response["dev_otp"] = otp_code
    return response


def verify_otp(
    conn: DBConnectionWrapper,
    *,
    email: str,
    otp: str,
    purpose: str = "otp_verification",
) -> dict[str, Any]:
    row = conn.fetchone(
        """
        SELECT * FROM email_otp
        WHERE email = ? AND purpose = ? AND is_used = 0
        ORDER BY id DESC
        LIMIT 1
        """,
        (email, purpose),
    )

    if not row:
        return {"verified": False, "reason": "No active OTP found for this email and purpose"}

    now_dt = datetime.now(timezone.utc)
    exp_val = row["expires_at"]
    expires_dt = exp_val if isinstance(exp_val, datetime) else datetime.fromisoformat(str(exp_val))
    if expires_dt.tzinfo is None:
        expires_dt = expires_dt.replace(tzinfo=timezone.utc)

    if now_dt > expires_dt:
        conn.execute("UPDATE email_otp SET is_used = 1 WHERE id = ?", (row["id"],))
        return {"verified": False, "reason": "OTP has expired"}

    if row["attempts"] >= row["max_attempts"]:
        conn.execute("UPDATE email_otp SET is_used = 1 WHERE id = ?", (row["id"],))
        return {"verified": False, "reason": "Maximum verification attempts exceeded"}

    if _hash_value(otp) != row["otp_hash"]:
        conn.execute("UPDATE email_otp SET attempts = attempts + 1 WHERE id = ?", (row["id"],))
        remaining = row["max_attempts"] - (row["attempts"] + 1)
        return {
            "verified": False,
            "reason": "Invalid OTP code",
            "attempts_remaining": max(0, remaining),
        }

    verification_token = secrets.token_urlsafe(32)
    conn.execute(
        """
        UPDATE email_otp
        SET is_used = 1, verified_at = ?, token_hash = ?
        WHERE id = ?
        """,
        (utc_now_str(), _hash_value(verification_token), row["id"]),
    )
    return {
        "verified": True,
        "email": email,
        "purpose": purpose,
        "verification_token": verification_token,
    }
