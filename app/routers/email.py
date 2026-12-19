import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.database import db_session, utc_now_str
from app.models import (
    EmailSendRequest,
    EmailTemplateCreate,
    EmailTemplateUpdate,
    OtpSendRequest,
    OtpVerifyRequest,
)
from app.services.email_service import send_email
from app.services.otp_service import create_and_send_otp, verify_otp

router = APIRouter(prefix="/email", tags=["Email & OTP"])


def _row_to_template(row: dict[str, Any]) -> dict[str, Any]:
    variables = row.get("variables")
    if isinstance(variables, str):
        variables = json.loads(variables)
    return {
        "id": int(row["id"]),
        "template_key": row["template_key"],
        "name": row["name"],
        "subject": row["subject"],
        "html_body": row["html_body"],
        "text_body": row.get("text_body"),
        "variables": variables or [],
        "is_active": bool(row["is_active"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


@router.post("/send")
def send_email_endpoint(payload: EmailSendRequest) -> dict[str, Any]:
    with db_session() as conn:
        try:
            return send_email(
                conn,
                recipient=payload.recipient,
                subject=payload.subject,
                template_key=payload.template_key,
                variables=payload.variables,
                html_body=payload.html_body,
                text_body=payload.text_body,
                email_type=payload.email_type,
                metadata=payload.metadata,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/otp/send")
def send_otp_endpoint(payload: OtpSendRequest) -> dict[str, Any]:
    with db_session() as conn:
        return create_and_send_otp(conn, email=payload.email, purpose=payload.purpose)


@router.post("/otp/verify")
def verify_otp_endpoint(payload: OtpVerifyRequest) -> dict[str, Any]:
    with db_session() as conn:
        result = verify_otp(conn, email=payload.email, otp=payload.otp, purpose=payload.purpose)
        if not result["verified"]:
            raise HTTPException(status_code=400, detail=result)
        return result


@router.get("/logs")
def list_email_logs(
    recipient: str | None = None,
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, Any]]:
    query = "SELECT * FROM email_logs WHERE 1=1"
    params: list[Any] = []
    if recipient:
        query += " AND LOWER(recipient) = LOWER(?)"
        params.append(recipient)
    if status:
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    with db_session() as conn:
        rows = conn.fetchall(query, params)
        out = []
        for r in rows:
            meta = r.get("metadata")
            if isinstance(meta, str):
                meta = json.loads(meta)
            out.append(
                {
                    "id": int(r["id"]),
                    "recipient": r["recipient"],
                    "subject": r["subject"],
                    "template_key": r.get("template_key"),
                    "email_type": r["email_type"],
                    "status": r["status"],
                    "message_id": r.get("message_id"),
                    "error_message": r.get("error_message"),
                    "metadata": meta or {},
                    "created_at": str(r["created_at"]),
                }
            )
        return out


@router.get("/templates")
def list_templates() -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.fetchall("SELECT * FROM email_templates ORDER BY template_key")
        return [_row_to_template(r) for r in rows]


@router.post("/templates", status_code=201)
def create_template(payload: EmailTemplateCreate) -> dict[str, Any]:
    with db_session() as conn:
        try:
            conn.execute(
                """
                INSERT INTO email_templates
                    (template_key, name, subject, html_body, text_body, variables, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.template_key,
                    payload.name,
                    payload.subject,
                    payload.html_body,
                    payload.text_body,
                    json.dumps(payload.variables),
                    1 if payload.is_active else 0,
                ),
            )
        except Exception as exc:
            raise HTTPException(status_code=409, detail="Template key already exists") from exc

        row = conn.fetchone(
            "SELECT * FROM email_templates WHERE template_key = ?",
            (payload.template_key,),
        )
        return _row_to_template(row)


@router.patch("/templates/{template_key}")
def update_template(template_key: str, payload: EmailTemplateUpdate) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    with db_session() as conn:
        existing = conn.fetchone(
            "SELECT * FROM email_templates WHERE template_key = ?",
            (template_key,),
        )
        if not existing:
            raise HTTPException(status_code=404, detail="Template not found")

        if updates:
            col_map: dict[str, Any] = {}
            for k, v in updates.items():
                if k == "variables":
                    col_map[k] = json.dumps(v)
                elif k == "is_active":
                    col_map[k] = 1 if v else 0
                else:
                    col_map[k] = v
            if conn.backend == "sqlite":
                col_map["updated_at"] = utc_now_str()
            set_clause = ", ".join(f"{c} = ?" for c in col_map)
            conn.execute(
                f"UPDATE email_templates SET {set_clause} WHERE template_key = ?",
                list(col_map.values()) + [template_key],
            )

        row = conn.fetchone(
            "SELECT * FROM email_templates WHERE template_key = ?",
            (template_key,),
        )
        return _row_to_template(row)
