"""
Central place for all outgoing email.

Two kinds of email in this app:
1. PLATFORM emails (signup OTP, forgot-password OTP) — always sent from the
   platform's own SMTP (settings.EMAIL_HOST_USER). Never the owner's.
2. OWNER emails (invite, invoice, reminders, settlement, removal) — sent
   from the OWNER's own connected Gmail (via their saved App Password), so
   customers see mail coming from their actual PG/gym/coaching owner, and
   we don't hit shared platform sending limits. If an owner hasn't
   connected their SMTP yet, we silently skip (no email sent) rather than
   send from a platform address the owner doesn't control.
"""
import logging

from django.conf import settings as django_settings
from django.core.mail import get_connection, EmailMultiAlternatives, send_mail

logger = logging.getLogger('app.email')


def send_platform_email(subject, message, recipient_list):
    """
    Sends OTP / account-level emails from the PLATFORM's own Gmail
    (settings.EMAIL_HOST_USER / EMAIL_HOST_PASSWORD, read from .env).
    Logs a clear error instead of silently failing, so a missing/incorrect
    .env setup shows up immediately in the console/logs during development.
    """
    if not django_settings.EMAIL_HOST_USER or not django_settings.EMAIL_HOST_PASSWORD:
        logger.error(
            "OTP email NOT sent — platform EMAIL_HOST_USER/EMAIL_HOST_PASSWORD are not set. "
            "Add them to your .env file (see .env.example). Subject was: %s", subject,
        )
        return False
    try:
        send_mail(subject=subject, message=message, from_email=None, recipient_list=recipient_list, fail_silently=False)
        return True
    except Exception as e:
        logger.error("OTP email failed to send to %s: %s", recipient_list, e)
        return False


def send_owner_email(owner, subject, text_body, recipient_list, html_body=None):
    """Send an email from the owner's own connected Gmail. No-op if not configured."""
    if not owner.has_smtp_configured():
        logger.warning("Owner email NOT sent — %s has no SMTP configured (Settings page). Subject: %s", owner.email, subject)
        return False

    try:
        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host='smtp.gmail.com', port=587, use_tls=True,
            username=owner.smtp_email,
            password=owner.get_smtp_app_password(),
            fail_silently=False,
        )
        msg = EmailMultiAlternatives(
            subject=subject, body=text_body, from_email=owner.smtp_email,
            to=recipient_list, connection=connection,
        )
        if html_body:
            msg.attach_alternative(html_body, "text/html")
        msg.send(fail_silently=False)
        return True
    except Exception as e:
        logger.error("Owner email failed for %s -> %s: %s", owner.email, recipient_list, e)
        return False


def send_owner_test_email(owner):
    return send_owner_email(
        owner,
        subject="Test email from LedgerHub",
        text_body="This is a test email — your SMTP is connected correctly.",
        recipient_list=[owner.smtp_email],
    )


def build_invoice_html(bill):
    membership = bill.membership
    folder = membership.folder
    customer = membership.customer
    rows = ""
    if folder.billing_type == 'fixed_variable':
        rows += f"<tr><td>Fixed Pay</td><td>₹{bill.fixed_amount}</td></tr>"
        for k, v in (bill.variable_breakdown or {}).items():
            rows += f"<tr><td>{k}</td><td>₹{v}</td></tr>"
    else:
        rows += f"<tr><td>Amount</td><td>₹{bill.total_due}</td></tr>"

    return f"""
    <div style="font-family:Arial,sans-serif; max-width:480px; margin:0 auto; border:1px solid #e5e8ef; border-radius:10px; overflow:hidden;">
      <div style="background:#2f6fed; color:#fff; padding:16px 20px;">
        <h2 style="margin:0;">Payment Received ✅</h2>
      </div>
      <div style="padding:20px;">
        <p>Hi {customer.first_name or customer.email},</p>
        <p>Your payment for <strong>{folder.name}</strong> ({bill.month.strftime('%B %Y')}) has been received. Thank you!</p>
        <table style="width:100%; border-collapse:collapse; margin-top:12px;">
          {rows}
          <tr style="font-weight:bold; border-top:2px solid #2f6fed;"><td style="padding-top:8px;">Total Paid</td><td style="padding-top:8px;">₹{bill.total_due}</td></tr>
        </table>
        <p style="margin-top:20px; color:#6b7280; font-size:13px;">— {folder.owner.business_name or folder.owner.email}</p>
      </div>
    </div>
    """
