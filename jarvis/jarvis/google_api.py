"""Thin Gmail/Calendar client. No delete, trash, filter or forwarding calls exist in this file."""
import base64
from email.message import EmailMessage

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from . import config

SCOPES = ["https://www.googleapis.com/auth/gmail.modify",
          "https://www.googleapis.com/auth/calendar.events"]
LABELS = {"action": "Jarvis/Action", "waiting": "Jarvis/Waiting", "fyi": "Jarvis/FYI"}


class Google:
    def __init__(self):
        token = config.ROOT / "token.json"
        creds = Credentials.from_authorized_user_file(token, SCOPES) if token.exists() else None
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        if not creds or not creds.valid:
            flow = InstalledAppFlow.from_client_secrets_file(config.ROOT / "credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        token.write_text(creds.to_json())
        token.chmod(0o600)
        self.gmail = build("gmail", "v1", credentials=creds, cache_discovery=False)
        self.cal = build("calendar", "v3", credentials=creds, cache_discovery=False)
        me = self.gmail.users().getProfile(userId="me").execute()["emailAddress"]
        if me.lower() != config.ACCOUNT.lower():
            raise SystemExit(f"Signed in as {me}, but JARVIS_ACCOUNT is {config.ACCOUNT!r}. Refusing to start.")

    def search(self, query, limit=20):
        msgs = self.gmail.users().messages()
        out = []
        for m in msgs.list(userId="me", q=query, maxResults=min(limit, 40)).execute().get("messages", []):
            d = msgs.get(userId="me", id=m["id"], format="metadata",
                         metadataHeaders=["From", "To", "Subject", "Date"]).execute()
            head = {h["name"]: h["value"] for h in d["payload"]["headers"]}
            out.append({"id": m["id"], "thread_id": d["threadId"], "snippet": d.get("snippet", ""), **head})
        return out

    def thread(self, thread_id):
        data = self.gmail.users().threads().get(userId="me", id=thread_id, format="full").execute()
        out = []
        for m in data["messages"][-6:]:
            head = {h["name"]: h["value"] for h in m["payload"]["headers"]}
            out.append({"id": m["id"], "from": head.get("From"), "date": head.get("Date"),
                        "subject": head.get("Subject"), "body": _text(m["payload"])[:4000]})
        return out

    def label(self, message_id, category):
        name = LABELS[category]
        labels = self.gmail.users().labels()
        found = {l["name"]: l["id"] for l in labels.list(userId="me").execute()["labels"]}
        label_id = found.get(name) or labels.create(userId="me", body={"name": name}).execute()["id"]
        self.gmail.users().messages().modify(userId="me", id=message_id,
                                             body={"addLabelIds": [label_id]}).execute()

    def _mime(self, p):
        msg = EmailMessage()
        msg["To"], msg["Subject"] = p["to"], p["subject"]
        if p.get("cc"):
            msg["Cc"] = p["cc"]
        if p.get("in_reply_to"):
            msg["In-Reply-To"] = msg["References"] = p["in_reply_to"]
        msg.set_content(p["body"])
        body = {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}
        if p.get("thread_id"):
            body["threadId"] = p["thread_id"]
        return body

    def draft(self, p):
        return self.gmail.users().drafts().create(userId="me", body={"message": self._mime(p)}).execute()["id"]

    def send(self, p):
        return self.gmail.users().messages().send(userId="me", body=self._mime(p)).execute()["id"]

    def events(self, start_iso, end_iso):
        items = self.cal.events().list(calendarId="primary", timeMin=start_iso, timeMax=end_iso,
                                       singleEvents=True, orderBy="startTime", maxResults=50).execute()["items"]
        return [{"title": e.get("summary"), "start": e["start"], "end": e["end"],
                 "attendees": [a["email"] for a in e.get("attendees", [])]} for e in items]

    def create_event(self, p):
        body = {"summary": p["title"],
                "start": {"dateTime": p["start"], "timeZone": config.TZ},
                "end": {"dateTime": p["end"], "timeZone": config.TZ},
                "attendees": [{"email": a} for a in p.get("attendees", [])]}
        return self.cal.events().insert(calendarId="primary", body=body,
                                        sendUpdates="all" if body["attendees"] else "none").execute()["id"]


def _text(part):
    if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(part["body"]["data"] + "==").decode("utf-8", "replace")
    return "\n".join(filter(None, (_text(p) for p in part.get("parts", []))))
