import json
import os
import urllib.request
from django.core.mail.backends.base import BaseEmailBackend

class BrevoBackend(BaseEmailBackend):
    """Sends mail through Brevo's HTTPS API, which works on Render's free plan (SMTP ports are blocked there)."""
    def send_messages(self, messages):
        sent = 0
        for m in messages:
            body = {"sender": {"email": m.from_email.split("<")[-1].strip(" >"), "name": "Velora"},
                    "to": [{"email": a} for a in m.to], "subject": m.subject, "textContent": m.body}
            req = urllib.request.Request("https://api.brevo.com/v3/smtp/email", json.dumps(body).encode(), method="POST",
                headers={"api-key": os.environ["BREVO_API_KEY"], "content-type": "application/json", "accept": "application/json"})
            try:
                urllib.request.urlopen(req, timeout=10).read()
                sent += 1
            except Exception:
                if not self.fail_silently:
                    raise
        return sent
