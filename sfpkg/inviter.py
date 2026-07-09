"""
InvitationSender - turns a WizardResult's invitations into actual emails,
each carrying the login link/token and optional sample documents (sources)
as attachments, per the SD requirement: "make a complete FORUM just by
sending email with invitation / sample of docs".

Two modes:
  - dry_run=True (default): nothing is sent over the network. Each invite
    is rendered as a .eml file on disk so it can be inspected or sent
    later by any mail client / MTA.
  - dry_run=False: sends via SMTP using the given SMTPConfig. Requires
    real, reachable SMTP credentials.
"""

import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path


@dataclass
class SMTPConfig:
    host: str
    port: int = 587
    username: str | None = None
    password: str | None = None
    use_tls: bool = True
    from_address: str = "no-reply@seedableforum.local"


@dataclass
class WhatsAppConfig:
    """Placeholder for a WhatsApp Business API sender.
    Wire this to a real provider (Twilio, Meta Cloud API, etc.) as needed.
    """
    api_url: str | None = None
    api_token: str | None = None


class InvitationSender:
    def __init__(self, smtp_config: SMTPConfig | None = None, whatsapp_config: WhatsAppConfig | None = None):
        self.smtp_config = smtp_config
        self.whatsapp_config = whatsapp_config

    # ------------------------------------------------------------------
    def _render_message(self, forum_title, invite, login_url, sample_docs):
        msg = EmailMessage()
        from_addr = self.smtp_config.from_address if self.smtp_config else "no-reply@seedableforum.local"
        msg["From"] = from_addr
        msg["To"] = invite["email"]
        msg["Subject"] = f"You're invited to \"{forum_title}\""

        body = (
            f"Hi {invite['name']},\n\n"
            f"You have been invited to join \"{forum_title}\".\n\n"
            f"To accept your invitation, open this link (or use the code below):\n"
            f"{login_url}\n\n"
            f"Invitation code: {invite['invitation_id']}\n"
            f"Access token: {invite['raw_token']}\n\n"
            f"This token is your initial login. After your first access you will be able "
            f"to set your own password or change your login method.\n\n"
        )
        if sample_docs:
            body += "A few sample documents from the forum's reading material are attached.\n\n"
        body += "See you there!\n"
        msg.set_content(body)

        for doc in sample_docs or []:
            msg.add_attachment(
                doc["content"], maintype="application", subtype="octet-stream",
                filename=doc["filename"],
            )
        return msg

    # ------------------------------------------------------------------
    def send_invitations(self, forum_title, invitations, *, login_url_template,
                          sample_docs=None, dry_run=True, output_dir=None):
        """
        login_url_template: string with "{invitation_id}" placeholder, e.g.
            "https://forum.example.org/accept?inv={invitation_id}"
        sample_docs: list of {"filename": str, "content": bytes} attached to every invite
        Returns list of dicts: {invitation_id, email, status, detail}
        """
        results = []
        email_invites = [i for i in invitations if i.get("email")]
        wa_invites = [i for i in invitations if not i.get("email") and i.get("whatsapp")]

        if dry_run:
            out_dir = Path(output_dir or "invitation_drafts")
            out_dir.mkdir(parents=True, exist_ok=True)
            for invite in email_invites:
                login_url = login_url_template.format(invitation_id=invite["invitation_id"])
                msg = self._render_message(forum_title, invite, login_url, sample_docs)
                eml_path = out_dir / f"{invite['invitation_id']}.eml"
                eml_path.write_bytes(bytes(msg))
                results.append({
                    "invitation_id": invite["invitation_id"], "email": invite["email"],
                    "status": "drafted", "detail": str(eml_path),
                })
            for invite in wa_invites:
                login_url = login_url_template.format(invitation_id=invite["invitation_id"])
                text = (
                    f"Hi {invite['name']}! You're invited to \"{forum_title}\".\n"
                    f"Join: {login_url}\nCode: {invite['invitation_id']}  Token: {invite['raw_token']}"
                )
                txt_path = out_dir / f"{invite['invitation_id']}_whatsapp.txt"
                txt_path.write_text(text, encoding="utf-8")
                results.append({
                    "invitation_id": invite["invitation_id"], "whatsapp": invite["whatsapp"],
                    "status": "drafted", "detail": str(txt_path),
                })
            return results

        # --- real send ---
        if not self.smtp_config:
            raise RuntimeError("SMTP config required to send real emails (dry_run=False)")

        with smtplib.SMTP(self.smtp_config.host, self.smtp_config.port, timeout=30) as server:
            if self.smtp_config.use_tls:
                server.starttls()
            if self.smtp_config.username:
                server.login(self.smtp_config.username, self.smtp_config.password)

            for invite in email_invites:
                login_url = login_url_template.format(invitation_id=invite["invitation_id"])
                msg = self._render_message(forum_title, invite, login_url, sample_docs)
                try:
                    server.send_message(msg)
                    results.append({
                        "invitation_id": invite["invitation_id"], "email": invite["email"],
                        "status": "sent", "detail": None,
                    })
                except Exception as e:
                    results.append({
                        "invitation_id": invite["invitation_id"], "email": invite["email"],
                        "status": "failed", "detail": str(e),
                    })

        for invite in wa_invites:
            # WhatsApp sending needs a real provider; report as unsent unless wired up.
            results.append({
                "invitation_id": invite["invitation_id"], "whatsapp": invite["whatsapp"],
                "status": "unsent", "detail": "No WhatsApp provider configured",
            })

        return results
