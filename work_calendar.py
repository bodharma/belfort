"""Read timed, non-cancelled meetings from the configured Google Workspace calendar."""

import os
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from history import customer_key


def context(event, internal):
    props = event.get("extendedProperties", {})
    fields = {**props.get("shared", {}), **props.get("private", {})}
    customer = fields.get("belfortCustomer")
    attendees = event.get("attendees", [])
    rep = os.getenv("BELFORT_REP_EMAIL", "").strip().casefold()
    if rep:
        invited = any(
            a.get("email", "").casefold() == rep
            and a.get("responseStatus") != "declined"
            for a in attendees
        )
        if (
            not invited
            and event.get("organizer", {}).get("email", "").casefold() != rep
        ):
            return None
    if not rep and any(
        a.get("self") and a.get("responseStatus") == "declined" for a in attendees
    ):
        return None
    if not customer and internal and not event.get("attendeesOmitted"):
        domains = {
            a["email"].rsplit("@", 1)[1].lower()
            for a in attendees
            if "@" in a.get("email", "")
            and not (
                a.get("self")
                or a.get("resource")
                or a.get("responseStatus") == "declined"
            )
        }
        external = domains - internal
        if len(external) == 1 and not external.intersection(
            {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com"}
        ):
            customer = external.pop()
    try:
        key = customer_key(customer) if customer else ""
    except ValueError:
        key = ""
    return {
        "id": event["id"],
        "name": event.get("summary") or "Scheduled meeting",
        "customer": key,
        "stage": str(fields.get("belfortStage", ""))[:80],
        "start": event["start"]["dateTime"],
        "end": event["end"]["dateTime"],
        "mode": fields.get("belfortType")
        if fields.get("belfortType") in ("mapping", "discovery")
        else "",
    }


def upcoming(fetch, calendar_id, now):
    internal = {
        s.strip().lower()
        for s in os.getenv("BELFORT_INTERNAL_DOMAINS", "").split(",")
        if s.strip()
    }
    params = {
        "singleEvents": "true",
        "orderBy": "startTime",
        "timeMin": now.isoformat(),
        "timeMax": (now + timedelta(days=1)).isoformat(),
        "maxResults": 250,
        "fields": "nextPageToken,items(id,summary,status,start,end,organizer,attendees,attendeesOmitted,extendedProperties,eventType)",
    }
    meetings = []
    while True:
        page = fetch(calendar_id, params)
        for event in page.get("items", []):
            if (
                event.get("status") == "cancelled"
                or event.get("eventType", "default") != "default"
            ):
                continue
            if not all(event.get(k, {}).get("dateTime") for k in ("start", "end")):
                continue
            item = context(event, internal)
            if item and datetime.fromisoformat(item["end"]) > now:
                meetings.append(item)
        token = page.get("nextPageToken")
        if not token:
            break
        params["pageToken"] = token
    matches = [
        e
        for e in meetings
        if datetime.fromisoformat(e["start"]) <= now + timedelta(minutes=10)
    ]
    return {
        "events": meetings,
        "auto": matches[0]["id"]
        if len(matches) == 1 and matches[0]["customer"]
        else "",
    }


def read_events(session, base, calendar_id):
    def fetch(key, params):
        url = base + "/calendars/" + quote(key, safe="") + "/events"
        response = session.get(url, params=params, timeout=10)
        response.raise_for_status()
        return response.json()

    return upcoming(fetch, calendar_id, datetime.now(timezone.utc))


def schedule():
    calendar_id = os.getenv("BELFORT_GOOGLE_CALENDAR_ID")
    if not calendar_id:
        return {"events": [], "auto": ""}
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/calendar.events.readonly"]
    )
    with AuthorizedSession(credentials) as session:
        return read_events(
            session, "https://www.googleapis.com/calendar/v3", calendar_id
        )
