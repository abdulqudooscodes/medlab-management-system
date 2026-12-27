"""Automatic email and SMS. Does nothing until configured; never breaks a page.

Email over HTTPS (works on Render free): BREVO_API_KEY, MAIL_FROM
or by SMTP: SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD
SMS:   SMS_URL, the gateway's HTTPS link containing {phone} and {message}
"""
import json
import logging
import os
import re
import smtplib
import ssl
import threading
from email.message import EmailMessage
from urllib.parse import quote
from urllib.request import Request, urlopen

from db import get_db_connection
from settings import load

log = logging.getLogger("medlab.notify")


def intl_phone(number):
    digits = re.sub(r"\D", "", number or "")
    code = load()["country_code"]
    if digits.startswith("00"):
        return digits[2:]
    if digits.startswith("0"):
        return code + digits[1:]
    return code + digits if len(digits) == 10 and digits[0] == "3" else digits


def email_ready():
    return bool((os.getenv("BREVO_API_KEY") and os.getenv("MAIL_FROM"))
                or os.getenv("SMTP_HOST"))


def send_by_api(to, subject, message):
    body = json.dumps({
        "sender": {"name": subject, "email": os.getenv("MAIL_FROM")},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": message,
    }).encode()
    urlopen(Request("https://api.brevo.com/v3/smtp/email", data=body, headers={
        "api-key": os.getenv("BREVO_API_KEY"),
        "Content-Type": "application/json"}), timeout=15).close()


def deliver(email, phone, message):
    lab = load()
    message = message.replace("MEDLAB", lab["lab_name"])
    api = (lab["email_on"] == "1" and os.getenv("BREVO_API_KEY")
           and os.getenv("MAIL_FROM"))
    host = lab["email_on"] == "1" and not api and os.getenv("SMTP_HOST")
    sms = lab["sms_on"] == "1" and os.getenv("SMS_URL")
    if api and email:
        try:
            send_by_api(email, lab["lab_name"], message)
        except Exception:
            log.exception("Email was not sent.")
    if host and email:
        try:
            mail = EmailMessage()
            mail["Subject"], mail["To"] = lab["lab_name"], email
            mail["From"] = os.getenv("SMTP_USER")
            mail.set_content(message)
            with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=15) as server:
                server.starttls(context=ssl.create_default_context())
                server.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD"))
                server.send_message(mail)
        except Exception:
            log.exception("Email was not sent.")
    if sms and intl_phone(phone):
        try:
            urlopen(sms.replace("{phone}", intl_phone(phone))
                       .replace("{message}", quote(message)), timeout=15).close()
        except Exception as error:  # the link holds the API key: do not log it
            log.error("SMS was not sent: %s", type(error).__name__)


def notify(patient_id, message):
    """Send in the background. Call only after the data has been saved."""
    try:
        with get_db_connection() as connection:
            row = connection.execute(
                "SELECT email, phone FROM patients WHERE patient_id = %s",
                (patient_id,)).fetchone()
        if row:
            threading.Thread(target=deliver, args=(row[0], row[1], message)).start()
    except Exception:
        log.exception("Notification failed.")
