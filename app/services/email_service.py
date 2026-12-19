import json
import smtplib
import uuid
from email.message import EmailMessage
from typing import Any

from app.config import (
    SMTP_FROM,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USE_TLS,
    SMTP_USER,
)
from app.database import DBConnectionWrapper, utc_now_str


def render_template_text(template_str: str, variables: dict[str, Any]) -> str:
    rendered = template_str
    for key, val in variables.items():
        rendered = rendered.replace(f"{{{{{key}}}}}", str(val))
    return rendered


def send_email(
    conn: DBConnectionWrapper,
    *,
    recipient: str,
    subject: str | None = None,
    template_key: str | None = None,
    variables: dict[str, Any] | None = None,
    html_body: str | None = None,
    text_body: str | None = None,
    email_type: str = "general",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    vars_dict = variables or {}
    resolved_subject = subject or ""
    resolved_html = html_body or ""
    resolved_text = text_body or ""

    if template_key:
        tpl = conn.fetchone(
            "SELECT * FROM email_templates WHERE template_key = ? AND is_active = 1",
            (template_key,),
        )
        if not tpl:
            raise ValueError(f"Active email template '{template_key}' not found")
        resolved_subject = resolved_subject or render_template_text(tpl["subject"], vars_dict)
        resolved_html = resolved_html or render_template_text(tpl["html_body"], vars_dict)
        resolved_text = resolved_text or render_template_text(tpl.get("text_body") or "", vars_dict)

    if not resolved_subject:
        raise ValueError("Email subject is required when template_key is not provided")

    status = "sent"
    message_id = f"<limetree-{uuid.uuid4().hex[:12]}@limetree.local>"
    error_message = None
    delivery_mode = "local-log"

    if SMTP_HOST:
        delivery_mode = "smtp"
        msg = EmailMessage()
        msg["Subject"] = resolved_subject
        msg["From"] = SMTP_FROM
        msg["To"] = recipient
        msg["Message-ID"] = message_id
        msg.set_content(resolved_text or resolved_subject)
        if resolved_html:
            msg.add_alternative(resolved_html, subtype="html")
        try:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
                if SMTP_USE_TLS:
                    server.starttls()
                if SMTP_USER and SMTP_PASSWORD:
                    server.login(SMTP_USER, SMTP_PASSWORD)
                server.send_message(msg)
        except Exception as exc:
            status = "failed"
            error_message = str(exc)

    now = utc_now_str()
    meta_payload = {**(metadata or {}), "delivery_mode": delivery_mode}
    cur = conn.execute(
        """
        INSERT INTO email_logs
            (recipient, subject, template_key, email_type, status, message_id, error_message, metadata)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            recipient,
            resolved_subject,
            template_key,
            email_type,
            status,
            message_id,
            error_message,
            json.dumps(meta_payload),
        ),
    )

    return {
        "log_id": cur.lastrowid,
        "recipient": recipient,
        "subject": resolved_subject,
        "template_key": template_key,
        "status": status,
        "message_id": message_id,
        "error_message": error_message,
        "delivery_mode": delivery_mode,
        "created_at": now,
    }
