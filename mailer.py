"""Transactional email delivery for password reset via SMTP."""

import os
import smtplib
import sys
from email.message import EmailMessage


def smtp_config():
    host = os.environ.get("ONERSENE_SMTP_HOST", "").strip()
    if not host:
        return None
    try:
        port = int(os.environ.get("ONERSENE_SMTP_PORT", "587"))
    except ValueError:
        port = 587
    user = os.environ.get("ONERSENE_SMTP_USER", "").strip()
    password = os.environ.get("ONERSENE_SMTP_PASSWORD", "")
    sender = os.environ.get("ONERSENE_SMTP_FROM", "").strip() or user or "noreply@onersene.local"
    use_tls = os.environ.get("ONERSENE_SMTP_TLS", "1").strip() != "0"
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "sender": sender,
        "use_tls": use_tls,
    }


def send_email(to_address, subject, text_body):
    """Send a plain-text email via SMTP, or log locally when SMTP is unconfigured."""
    config = smtp_config()
    if config is None:
        print(f"[onersene-mail] To: {to_address} | Subject: {subject}\n{text_body}", file=sys.stderr, flush=True)
        return False

    message = EmailMessage()
    message["From"] = config["sender"]
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(text_body)

    client_cls = smtplib.SMTP_SSL if config["port"] == 465 else smtplib.SMTP
    with client_cls(config["host"], config["port"], timeout=10) as client:
        if config["port"] != 465 and config["use_tls"]:
            client.starttls()
        if config["user"]:
            client.login(config["user"], config["password"])
        client.send_message(message)
    return True


def send_password_reset(to_address, reset_url):
    subject = "Önersene — Şifre sıfırlama bağlantısı"
    body = (
        "Merhaba,\n\n"
        "Önersene hesabın için şifre sıfırlama isteği aldık.\n"
        "Yeni şifreni belirlemek için aşağıdaki bağlantıyı aç:\n\n"
        f"{reset_url}\n\n"
        "Bu bağlantı 1 saat geçerlidir ve yalnızca tek sefer kullanılabilir.\n"
        "Bu isteği sen yapmadıysan bu e-postayı görmezden gelebilirsin.\n"
    )
    return send_email(to_address, subject, body)
