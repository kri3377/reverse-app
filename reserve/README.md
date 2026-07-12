# Reserve — Event Management System

A Flask + SQLite implementation of the Event Management System SRS, built for
the ACEM / Tribhuvan University minor project.

## Features (mapped to the SRS)

- **Registration & login** — real accounts with hashed passwords (Werkzeug);
  a role-tabbed sign-in screen (Admin / Organizer / Staff / Vendor / Attendee)
  so each account type has its own login tab
- **Role & permission management** — Admin, Organizer, Staff, Vendor, Attendee,
  each with different access (see `PERMISSIONS` in `app.py`)
- **Event management** — create, edit, delete, publish/close events
- **Venue management** — add, edit, remove venues; availability tracking
- **Reservations** — Attendees reserve a seat; Vendors reserve a stall/slot and
  describe what they'll be offering — request, approve, cancel; capacity enforcement
- **Attendance & check-in** — per-event roster, check-in, downloadable CSV report
- **Feedback & ratings** — attendees rate/comment, organizers reply
- **Notifications** — booking, reminder and feedback alerts per user
- **Search & filter** — by keyword, category, sortable by date/name/capacity
- **Reports** — event counts, payments, attendance, category breakdown, user activity

## Setup

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000**. The database (`reserve.db`) is created
automatically on first run, seeded with sample events, venues and accounts.

## Demo accounts

| Role      | Email                        | Password       |
|-----------|-------------------------------|----------------|
| Admin     | sabina.admin@reserve.np         | admin123       |
| Organizer | rohan.org@reserve.np            | organizer123   |
| Staff     | manisha.staff@reserve.np        | staff123       |
| Vendor    | bikash.vendor@reserve.np        | vendor123      |
| Attendee  | prakash@gmail.com             | attendee123    |

The login page has a tab per role — pick the matching tab before entering
credentials (an account only signs in through its own tab). New sign-ups via
`/register` can self-select **Attendee** or **Vendor**; Admin, Organizer and
Staff accounts are provisioned internally by an Admin from **Users & Roles**.

## Project structure

```
reserve/
├── app.py              # routes, auth, business logic
├── schema.sql          # SQLite schema
├── requirements.txt
├── static/
│   └── style.css
└── templates/
    ├── base.html        # sidebar shell
    ├── login.html / register.html
    ├── dashboard.html
    ├── events.html / event_form.html
    ├── venues.html / venue_form.html
    ├── reservations.html
    ├── attendance.html
    ├── feedback.html
    ├── search.html
    ├── reports.html
    ├── users.html
    └── notifications.html
```

## Notes

- `app.secret_key` in `app.py` is a placeholder — replace it before any real
  deployment.
- To reset all data, stop the server and delete `reserve.db`; it will be
  recreated with fresh seed data on the next run.
