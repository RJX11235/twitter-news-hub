import html
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List


def send_email_digest(new_items: List[Dict[str, Any]], config: Dict[str, Any]) -> None:
    email_cfg = config.get("email_notification", {})
    if not email_cfg.get("enabled", False):
        return

    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "465"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    email_to = os.getenv("EMAIL_TO", "").strip() or smtp_user

    if not (smtp_host and smtp_user and smtp_pass and email_to):
        print("[WARN] Email notification enabled, but SMTP env vars are incomplete. Skipping email.")
        return

    min_imp = int(email_cfg.get("min_importance", 4))
    highlights = [it for it in new_items if int(it.get("importance", 3)) >= min_imp]
    if not highlights:
        print(f"[INFO] No new items with importance >= {min_imp}; skipping email.")
        return

    site_url = config.get("site_url", "")
    prefix = email_cfg.get("subject_prefix", "[新闻简报]")
    subject = f"{prefix} {len(highlights)} 条重点新闻更新"

    rows_html = []
    for it in highlights[:15]:
        title = html.escape(it.get("title_zh", ""))
        summary = html.escape(it.get("summary_zh", ""))
        cat = html.escape(it.get("category", "其他"))
        url = html.escape(it.get("url", "#"))
        stars = "★" * int(it.get("importance", 3))
        rows_html.append(
            f"""
            <div style="margin-bottom:16px;padding:12px 14px;border:1px solid #e5e7eb;border-radius:8px;background:#ffffff;">
              <div style="font-size:12px;color:#2563eb;margin-bottom:4px;">[{cat}] {stars}</div>
              <div style="font-size:16px;font-weight:600;margin-bottom:6px;">
                <a href="{url}" style="color:#111827;text-decoration:none;">{title}</a>
              </div>
              <div style="font-size:14px;color:#4b5563;line-height:1.6;">{summary}</div>
            </div>
            """
        )

    site_banner = (
        f'<p style="margin-top:18px;"><a href="{html.escape(site_url)}" '
        f'style="display:inline-block;padding:10px 16px;background:#2563eb;color:#fff;border-radius:6px;text-decoration:none;">'
        f"打开我的分类新闻网站查看全部 →</a></p>"
        if site_url
        else ""
    )

    body_html = f"""
    <html>
      <body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f9fafb;padding:20px;color:#111827;">
        <h2 style="margin-top:0;">最新重点新闻（共 {len(highlights)} 条）</h2>
        {''.join(rows_html)}
        {site_banner}
      </body>
    </html>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = email_to
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
                server.login(smtp_user, smtp_pass)
                server.sendmail(smtp_user, [email_to], msg.as_string())
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
                server.starttls()
                server.login(smtp_user, smtp_pass)
                server.sendmail(smtp_user, [email_to], msg.as_string())
        print(f"[INFO] Sent email digest ({len(highlights)} items) to {email_to}")
    except Exception as exc:
        print(f"[WARN] Failed to send email digest: {exc}")
