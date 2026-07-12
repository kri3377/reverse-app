"""
Reserve - Event Management System
Institute of Engineering, Advanced College of Engineering and Management (ACEM)
Tribhuvan University

A Flask + SQLite implementation of the Event Management System SRS:
registration/login, event management, venue management, reservations,
attendance/check-in, feedback & ratings, notifications, report generation,
search & filter, and role & permission management.

Run:
    pip install -r requirements.txt
    python app.py
Then open http://127.0.0.1:5000
"""

import os
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for, session, flash, g, abort
)
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "reserve.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")

app = Flask(__name__)
app.secret_key = "reserve-dev-secret-key-change-in-production"

ROLES = ["Admin", "Organizer", "Staff", "Vendor", "Attendee"]

# Which roles may fully manage which area. "own" = only their own records.
PERMISSIONS = {
    "Admin":     {"events": "full", "venues": "full", "reservations": "full", "attendance": "full", "feedback": "full", "users": "full"},
    "Organizer": {"events": "own",  "venues": "full", "reservations": "full", "attendance": "full", "feedback": "respond", "users": "none"},
    "Staff":     {"events": "view", "venues": "view", "reservations": "view", "attendance": "full", "feedback": "view", "users": "none"},
    "Vendor":    {"events": "view", "venues": "view", "reservations": "own",  "attendance": "self", "feedback": "own",  "users": "none"},
    "Attendee":  {"events": "view", "venues": "view", "reservations": "own",  "attendance": "self", "feedback": "own", "users": "none"},
}

# Roles a person can pick for themselves on the public registration form.
# Admin / Organizer / Staff accounts are provisioned internally by an Admin.
SELF_REGISTER_ROLES = ["Attendee", "Vendor"]

# Short blurb shown on the login screen for each role tab.
ROLE_LOGIN_INFO = {
    "Admin":     "Full control over events, venues, users and reports.",
    "Organizer": "Create and run your own events and venues.",
    "Staff":     "Handle check-in, attendance and day-of operations.",
    "Vendor":    "Browse events, reserve a stall/slot and track your bookings.",
    "Attendee":  "Discover events, reserve a spot and leave feedback.",
}

# Demo credentials shown on the login screen, per role tab.
DEMO_CREDS = {
    "Admin":     ("sabina.admin@reserve.np", "admin123"),
    "Organizer": ("rohan.org@reserve.np", "organizer123"),
    "Staff":     ("manisha.staff@reserve.np", "staff123"),
    "Vendor":    ("bikash.vendor@reserve.np", "vendor123"),
    "Attendee":  ("prakash@gmail.com", "attendee123"),
}


# --------------------------------------------------------------------------- #
# Database helpers
# --------------------------------------------------------------------------- #
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create tables and seed sample data if the database doesn't exist yet."""
    fresh = not os.path.exists(DB_PATH)
    db = sqlite3.connect(DB_PATH)
    db.executescript(open(SCHEMA_PATH).read())

    def pw(raw):
        return generate_password_hash(raw)

    users = [
        ("Sabina Shrestha", "sabina.admin@reserve.np", pw("admin123"), "Admin"),
        ("Rohan Basnet", "rohan.org@reserve.np", pw("organizer123"), "Organizer"),
        ("Manisha Gurung", "manisha.staff@reserve.np", pw("staff123"), "Staff"),
        ("Bikash Karki", "bikash.vendor@reserve.np", pw("vendor123"), "Vendor"),
        ("Prakash Adhikari", "prakash@gmail.com", pw("attendee123"), "Attendee"),
        ("Sita Koirala", "sita@gmail.com", pw("attendee123"), "Attendee"),
    ]
    db.executemany(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?,?,?,?)", users
    )

    venues = [
        ("Soaltee Grand Hall", "Tahachal, Kathmandu", 800, "Parking, AV system, Catering kitchen", 1),
        ("Baber Mahal Courtyard", "Baber Mahal, Kathmandu", 250, "Open lawn, Heritage architecture", 1),
        ("Pokhara Lakeside Pavilion", "Lakeside, Pokhara", 400, "Lake view, Stage, Parking", 0),
    ]
    db.executemany(
        "INSERT INTO venues (name, address, capacity, facilities, available) VALUES (?,?,?,?,?)",
        venues,
    )

    events = [
        ("ACEM Tech Summit 2026", "Annual college technology and innovation summit.", "2026-08-14", "10:00", 1, 400, "Conference", 2, "Open"),
        ("Kathmandu Wedding Expo", "Vendor showcase for wedding planning services.", "2026-09-02", "11:00", 2, 200, "Expo", 2, "Open"),
        ("Dashain Cultural Night", "Music, dance and food celebrating Dashain.", "2026-10-18", "17:00", 3, 350, "Cultural", 2, "Closed"),
    ]
    db.executemany(
        """INSERT INTO events (name, description, date, time, venue_id, capacity, category, organizer_id, status)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        events,
    )

    reservations = [
        (1, 5, "Confirmed", "2026-07-01", "Attendee", ""),
        (1, 6, "Confirmed", "2026-07-03", "Attendee", ""),
        (2, 5, "Pending", "2026-07-10", "Attendee", ""),
        (2, 4, "Confirmed", "2026-07-05", "Vendor", "10x10 ft stall showcasing wedding decor and lighting packages."),
    ]
    db.executemany(
        "INSERT INTO reservations (event_id, user_id, status, date, type, notes) VALUES (?,?,?,?,?,?)",
        reservations,
    )

    feedback = [
        (3, 5, 5, "Beautifully organized, loved the cultural performances.", ""),
    ]
    db.executemany(
        "INSERT INTO feedback (event_id, user_id, rating, comment, response) VALUES (?,?,?,?,?)",
        feedback,
    )

    notifications = [
        (4, "Your reservation for ACEM Tech Summit 2026 is confirmed.", "Booking", "2 days ago"),
        (2, "New feedback received on Dashain Cultural Night.", "Feedback", "1 day ago"),
        (4, "Reminder: ACEM Tech Summit 2026 is coming up soon.", "Reminder", "5 hours ago"),
    ]
    db.executemany(
        "INSERT INTO notifications (user_id, message, type, created_at) VALUES (?,?,?,?)",
        notifications,
    )

    db.commit()
    db.close()
    if fresh:
        print(f"Initialized new database at {DB_PATH} with seed data.")


# --------------------------------------------------------------------------- #
# Auth / permission helpers
# --------------------------------------------------------------------------- #
def current_user():
    if "user_id" not in session:
        return None
    db = get_db()
    return db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def can(area):
    user = current_user()
    if user is None:
        return "none"
    return PERMISSIONS[user["role"]].get(area, "none")


def require_permission(area, *levels):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if can(area) not in levels:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


@app.context_processor
def inject_globals():
    user = current_user()
    unread = 0
    if user:
        db = get_db()
        unread = db.execute(
            "SELECT COUNT(*) c FROM notifications WHERE user_id = ?", (user["id"],)
        ).fetchone()["c"]
    return dict(current_user=user, can=can, unread_count=unread, ROLES=ROLES)


def notify(db, user_id, message, ntype):
    db.execute(
        "INSERT INTO notifications (user_id, message, type, created_at) VALUES (?,?,?,?)",
        (user_id, message, ntype, "just now"),
    )


# --------------------------------------------------------------------------- #
# Auth routes
# --------------------------------------------------------------------------- #
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        role = request.form.get("role", "Attendee")
        if role not in SELF_REGISTER_ROLES:
            role = "Attendee"
        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            flash("An account with that email already exists.", "error")
            return render_template("register.html", role=role, roles=SELF_REGISTER_ROLES)
        if not name or not email or len(password) < 6:
            flash("Please provide a name, email, and a password of at least 6 characters.", "error")
            return render_template("register.html", role=role, roles=SELF_REGISTER_ROLES)
        db.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?,?,?,?)",
            (name, email, generate_password_hash(password), role),
        )
        db.commit()
        flash(f"{role} account created. You can now sign in.", "success")
        return redirect(url_for("login", role=role))
    role = request.args.get("role", "Attendee")
    if role not in SELF_REGISTER_ROLES:
        role = "Attendee"
    return render_template("register.html", role=role, roles=SELF_REGISTER_ROLES)


@app.route("/login", methods=["GET", "POST"])
def login():
    selected_role = request.values.get("role", "Admin")
    if selected_role not in ROLES:
        selected_role = "Admin"
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        role = request.form.get("role", selected_role)
        if role not in ROLES:
            role = selected_role
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Incorrect email or password.", "error")
            return render_template("login.html", role=role, roles=ROLES, role_info=ROLE_LOGIN_INFO, demo_creds=DEMO_CREDS)
        if user["role"] != role:
            flash(f"That account is registered as {user['role']}, not {role}. Pick the matching tab above.", "error")
            return render_template("login.html", role=role, roles=ROLES, role_info=ROLE_LOGIN_INFO, demo_creds=DEMO_CREDS)
        session["user_id"] = user["id"]
        return redirect(url_for("dashboard"))
    return render_template("login.html", role=selected_role, roles=ROLES, role_info=ROLE_LOGIN_INFO, demo_creds=DEMO_CREDS)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# --------------------------------------------------------------------------- #
# Dashboard
# --------------------------------------------------------------------------- #
@app.route("/")
@login_required
def dashboard():
    db = get_db()
    open_events = db.execute("SELECT COUNT(*) c FROM events WHERE status='Open'").fetchone()["c"]
    total_res = db.execute("SELECT COUNT(*) c FROM reservations").fetchone()["c"]
    avg_rating_row = db.execute("SELECT AVG(rating) a FROM feedback").fetchone()
    avg_rating = round(avg_rating_row["a"], 1) if avg_rating_row["a"] else None
    my_notifs = db.execute(
        "SELECT COUNT(*) c FROM notifications WHERE user_id=?", (current_user()["id"],)
    ).fetchone()["c"]

    upcoming = db.execute(
        """SELECT e.*, v.name AS venue_name,
                  (SELECT COUNT(*) FROM reservations r WHERE r.event_id = e.id) AS res_count
           FROM events e LEFT JOIN venues v ON v.id = e.venue_id
           WHERE e.status = 'Open' ORDER BY e.date ASC LIMIT 5"""
    ).fetchall()

    return render_template(
        "dashboard.html",
        open_events=open_events, total_res=total_res, avg_rating=avg_rating,
        my_notifs=my_notifs, upcoming=upcoming,
    )


# --------------------------------------------------------------------------- #
# Events
# --------------------------------------------------------------------------- #
@app.route("/events")
@login_required
def events_list():
    db = get_db()
    query = """SELECT e.*, v.name AS venue_name,
                      (SELECT COUNT(*) FROM reservations r WHERE r.event_id = e.id AND r.status != 'Cancelled') AS res_count
               FROM events e LEFT JOIN venues v ON v.id = e.venue_id"""
    params = ()
    if can("events") == "own":
        query += " WHERE e.organizer_id = ?"
        params = (current_user()["id"],)
    query += " ORDER BY e.date ASC"
    events = db.execute(query, params).fetchall()
    my_reservations = {
        r["event_id"] for r in db.execute(
            "SELECT event_id FROM reservations WHERE user_id=? AND status!='Cancelled'",
            (current_user()["id"],),
        ).fetchall()
    }
    return render_template("events.html", events=events, my_reservations=my_reservations)


@app.route("/events/new", methods=["GET", "POST"])
@login_required
@require_permission("events", "full", "own")
def event_new():
    db = get_db()
    venues = db.execute("SELECT * FROM venues ORDER BY name").fetchall()
    if request.method == "POST":
        db.execute(
            """INSERT INTO events (name, description, date, time, venue_id, capacity, category, organizer_id, status)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                request.form["name"].strip(), request.form["description"].strip(),
                request.form["date"], request.form["time"], request.form["venue_id"],
                int(request.form["capacity"] or 0), request.form["category"],
                current_user()["id"], request.form["status"],
            ),
        )
        db.commit()
        flash("Event published.", "success")
        return redirect(url_for("events_list"))
    return render_template("event_form.html", event=None, venues=venues)


@app.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
@login_required
@require_permission("events", "full", "own")
def event_edit(event_id):
    db = get_db()
    event = db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if event is None:
        abort(404)
    if can("events") == "own" and event["organizer_id"] != current_user()["id"]:
        abort(403)
    venues = db.execute("SELECT * FROM venues ORDER BY name").fetchall()
    if request.method == "POST":
        db.execute(
            """UPDATE events SET name=?, description=?, date=?, time=?, venue_id=?,
               capacity=?, category=?, status=? WHERE id=?""",
            (
                request.form["name"].strip(), request.form["description"].strip(),
                request.form["date"], request.form["time"], request.form["venue_id"],
                int(request.form["capacity"] or 0), request.form["category"],
                request.form["status"], event_id,
            ),
        )
        db.commit()
        flash("Event updated.", "success")
        return redirect(url_for("events_list"))
    return render_template("event_form.html", event=event, venues=venues)


@app.route("/events/<int:event_id>/delete", methods=["POST"])
@login_required
@require_permission("events", "full", "own")
def event_delete(event_id):
    db = get_db()
    event = db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if event and can("events") == "own" and event["organizer_id"] != current_user()["id"]:
        abort(403)
    db.execute("DELETE FROM reservations WHERE event_id=?", (event_id,))
    db.execute("DELETE FROM attendance WHERE event_id=?", (event_id,))
    db.execute("DELETE FROM feedback WHERE event_id=?", (event_id,))
    db.execute("DELETE FROM events WHERE id=?", (event_id,))
    db.commit()
    flash("Event deleted.", "success")
    return redirect(url_for("events_list"))


@app.route("/events/<int:event_id>/reserve", methods=["POST"])
@login_required
def event_reserve(event_id):
    db = get_db()
    user = current_user()
    is_vendor = user["role"] == "Vendor"
    event = db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if event is None:
        abort(404)
    existing = db.execute(
        "SELECT * FROM reservations WHERE event_id=? AND user_id=? AND status != 'Cancelled'",
        (event_id, user["id"]),
    ).fetchone()
    if existing:
        flash(f"You already have a{' stall' if is_vendor else ''} reservation for this event.", "error")
        return redirect(url_for("events_list"))
    count = db.execute(
        "SELECT COUNT(*) c FROM reservations WHERE event_id=? AND status != 'Cancelled'", (event_id,)
    ).fetchone()["c"]
    if count >= event["capacity"]:
        flash("This event is fully booked.", "error")
        return redirect(url_for("events_list"))

    if is_vendor:
        notes = request.form.get("stall_notes", "").strip()
        if not notes:
            flash("Tell the organizer what you'll be offering at your stall.", "error")
            return redirect(url_for("events_list"))
        res_type = "Vendor"
    else:
        notes = ""
        res_type = "Attendee"

    db.execute(
        "INSERT INTO reservations (event_id, user_id, status, date, type, notes) VALUES (?,?,?,?,?,?)",
        (event_id, user["id"], "Pending", datetime.now().strftime("%Y-%m-%d"), res_type, notes),
    )
    if is_vendor:
        notify(db, user["id"], f"Stall request for {event['name']} submitted. Awaiting confirmation.", "Booking")
        flash("Stall requested.", "success")
    else:
        notify(db, user["id"], f"Reservation requested for {event['name']}. Awaiting confirmation.", "Booking")
        flash("Reservation requested.", "success")
    db.commit()
    return redirect(url_for("events_list"))


# --------------------------------------------------------------------------- #
# Venues
# --------------------------------------------------------------------------- #
@app.route("/venues")
@login_required
def venues_list():
    db = get_db()
    venues = db.execute("SELECT * FROM venues ORDER BY name").fetchall()
    return render_template("venues.html", venues=venues)


@app.route("/venues/new", methods=["GET", "POST"])
@login_required
@require_permission("venues", "full")
def venue_new():
    if request.method == "POST":
        db = get_db()
        db.execute(
            "INSERT INTO venues (name, address, capacity, facilities, available) VALUES (?,?,?,?,?)",
            (
                request.form["name"].strip(), request.form["address"].strip(),
                int(request.form["capacity"] or 0), request.form["facilities"].strip(),
                1 if request.form["available"] == "true" else 0,
            ),
        )
        db.commit()
        flash("Venue added.", "success")
        return redirect(url_for("venues_list"))
    return render_template("venue_form.html", venue=None)


@app.route("/venues/<int:venue_id>/edit", methods=["GET", "POST"])
@login_required
@require_permission("venues", "full")
def venue_edit(venue_id):
    db = get_db()
    venue = db.execute("SELECT * FROM venues WHERE id=?", (venue_id,)).fetchone()
    if venue is None:
        abort(404)
    if request.method == "POST":
        db.execute(
            "UPDATE venues SET name=?, address=?, capacity=?, facilities=?, available=? WHERE id=?",
            (
                request.form["name"].strip(), request.form["address"].strip(),
                int(request.form["capacity"] or 0), request.form["facilities"].strip(),
                1 if request.form["available"] == "true" else 0, venue_id,
            ),
        )
        db.commit()
        flash("Venue updated.", "success")
        return redirect(url_for("venues_list"))
    return render_template("venue_form.html", venue=venue)


@app.route("/venues/<int:venue_id>/delete", methods=["POST"])
@login_required
@require_permission("venues", "full")
def venue_delete(venue_id):
    db = get_db()
    db.execute("DELETE FROM venues WHERE id=?", (venue_id,))
    db.commit()
    flash("Venue removed.", "success")
    return redirect(url_for("venues_list"))


# --------------------------------------------------------------------------- #
# Reservations
# --------------------------------------------------------------------------- #
@app.route("/reservations")
@login_required
def reservations_list():
    db = get_db()
    query = """SELECT r.*, e.name AS event_name, u.name AS user_name
               FROM reservations r
               JOIN events e ON e.id = r.event_id
               JOIN users u ON u.id = r.user_id"""
    params = ()
    if can("reservations") == "own":
        query += " WHERE r.user_id = ?"
        params = (current_user()["id"],)
    query += " ORDER BY r.date DESC"
    reservations = db.execute(query, params).fetchall()
    return render_template("reservations.html", reservations=reservations)


@app.route("/reservations/<int:res_id>/status", methods=["POST"])
@login_required
def reservation_status(res_id):
    db = get_db()
    new_status = request.form["status"]
    res = db.execute("SELECT * FROM reservations WHERE id=?", (res_id,)).fetchone()
    if res is None:
        abort(404)
    perm = can("reservations")
    if new_status == "Confirmed" and perm != "full":
        abort(403)
    if new_status == "Cancelled" and perm not in ("full", "own"):
        abort(403)
    if perm == "own" and res["user_id"] != current_user()["id"]:
        abort(403)
    db.execute("UPDATE reservations SET status=? WHERE id=?", (new_status, res_id))
    event = db.execute("SELECT * FROM events WHERE id=?", (res["event_id"],)).fetchone()
    notify(db, res["user_id"], f"Your reservation for {event['name']} is now {new_status.lower()}.", "Booking")
    db.commit()
    flash(f"Reservation {new_status.lower()}.", "success")
    return redirect(url_for("reservations_list"))


# --------------------------------------------------------------------------- #
# Attendance & check-in
# --------------------------------------------------------------------------- #
@app.route("/attendance")
@login_required
@require_permission("attendance", "full", "view")
def attendance_page():
    db = get_db()
    events = db.execute("SELECT * FROM events ORDER BY date").fetchall()
    event_id = request.args.get("event_id", type=int) or (events[0]["id"] if events else None)

    rows = []
    if event_id:
        confirmed = db.execute(
            """SELECT r.*, u.name AS user_name FROM reservations r
               JOIN users u ON u.id = r.user_id
               WHERE r.event_id=? AND r.status='Confirmed'""",
            (event_id,),
        ).fetchall()
        for r in confirmed:
            att = db.execute(
                "SELECT * FROM attendance WHERE event_id=? AND user_id=?", (event_id, r["user_id"])
            ).fetchone()
            if att is None:
                db.execute(
                    "INSERT INTO attendance (event_id, user_id, checked_in, time) VALUES (?,?,0,NULL)",
                    (event_id, r["user_id"]),
                )
                db.commit()
                att = db.execute(
                    "SELECT * FROM attendance WHERE event_id=? AND user_id=?", (event_id, r["user_id"])
                ).fetchone()
            rows.append({"reservation": r, "attendance": att})

    return render_template("attendance.html", events=events, event_id=event_id, rows=rows)


@app.route("/attendance/<int:att_id>/checkin", methods=["POST"])
@login_required
@require_permission("attendance", "full")
def attendance_checkin(att_id):
    db = get_db()
    db.execute(
        "UPDATE attendance SET checked_in=1, time=? WHERE id=?",
        (datetime.now().strftime("%I:%M %p"), att_id),
    )
    db.commit()
    att = db.execute("SELECT * FROM attendance WHERE id=?", (att_id,)).fetchone()
    flash("Checked in.", "success")
    return redirect(url_for("attendance_page", event_id=att["event_id"]))


@app.route("/attendance/report/<int:event_id>")
@login_required
@require_permission("attendance", "full", "view")
def attendance_report(event_id):
    db = get_db()
    event = db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    rows = db.execute(
        """SELECT a.*, u.name AS user_name FROM attendance a
           JOIN users u ON u.id = a.user_id WHERE a.event_id=?""",
        (event_id,),
    ).fetchall()
    lines = ["Attendee,Status,Time"]
    for r in rows:
        status = "Checked in" if r["checked_in"] else "Absent"
        lines.append(f"{r['user_name']},{status},{r['time'] or '-'}")
    csv_data = "\n".join(lines)
    from flask import Response
    filename = f"attendance-{event['name'].replace(' ', '-')}.csv"
    return Response(
        csv_data, mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename={filename}"},
    )


# --------------------------------------------------------------------------- #
# Feedback & ratings
# --------------------------------------------------------------------------- #
@app.route("/feedback", methods=["GET"])
@login_required
def feedback_page():
    db = get_db()
    query = """SELECT f.*, e.name AS event_name, u.name AS user_name
               FROM feedback f JOIN events e ON e.id=f.event_id JOIN users u ON u.id=f.user_id"""
    params = ()
    if can("feedback") == "own":
        query += " WHERE f.user_id=?"
        params = (current_user()["id"],)
    feedback_rows = db.execute(query, params).fetchall()

    eligible_events = []
    if can("feedback") == "own":
        eligible_events = db.execute(
            """SELECT e.* FROM events e
               JOIN reservations r ON r.event_id = e.id
               WHERE r.user_id=? AND r.status='Confirmed'""",
            (current_user()["id"],),
        ).fetchall()

    return render_template("feedback.html", feedback_rows=feedback_rows, eligible_events=eligible_events)


@app.route("/feedback/new", methods=["POST"])
@login_required
@require_permission("feedback", "own")
def feedback_new():
    db = get_db()
    event_id = int(request.form["event_id"])
    rating = int(request.form["rating"])
    comment = request.form["comment"].strip()
    db.execute(
        "INSERT INTO feedback (event_id, user_id, rating, comment, response) VALUES (?,?,?,?,?)",
        (event_id, current_user()["id"], rating, comment, ""),
    )
    event = db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    notify(db, event["organizer_id"], f"New feedback received on {event['name']}.", "Feedback")
    db.commit()
    flash("Thanks — feedback submitted.", "success")
    return redirect(url_for("feedback_page"))


@app.route("/feedback/<int:fb_id>/respond", methods=["POST"])
@login_required
@require_permission("feedback", "full", "respond")
def feedback_respond(fb_id):
    db = get_db()
    db.execute("UPDATE feedback SET response=? WHERE id=?", (request.form["response"].strip(), fb_id))
    db.commit()
    flash("Response posted.", "success")
    return redirect(url_for("feedback_page"))


# --------------------------------------------------------------------------- #
# Search & filter
# --------------------------------------------------------------------------- #
@app.route("/search")
@login_required
def search_page():
    db = get_db()
    keyword = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    sort = request.args.get("sort", "date")

    sql = """SELECT e.*, v.name AS venue_name, v.address AS venue_address
              FROM events e LEFT JOIN venues v ON v.id = e.venue_id WHERE 1=1"""
    params = []
    if keyword:
        sql += " AND (e.name LIKE ? OR e.description LIKE ?)"
        params += [f"%{keyword}%", f"%{keyword}%"]
    if category:
        sql += " AND e.category = ?"
        params.append(category)

    sort_map = {"date": "e.date ASC", "name": "e.name ASC", "capacity": "e.capacity DESC"}
    sql += " ORDER BY " + sort_map.get(sort, "e.date ASC")

    results = db.execute(sql, params).fetchall()
    categories = [r["category"] for r in db.execute("SELECT DISTINCT category FROM events").fetchall()]
    return render_template(
        "search.html", results=results, categories=categories,
        keyword=keyword, category=category, sort=sort,
    )


# --------------------------------------------------------------------------- #
# Reports
# --------------------------------------------------------------------------- #
@app.route("/reports")
@login_required
def reports_page():
    db = get_db()
    total_events = db.execute("SELECT COUNT(*) c FROM events").fetchone()["c"]
    total_revenue = db.execute(
        "SELECT COALESCE(SUM(amount),0) s FROM payments WHERE status='Paid'"
    ).fetchone()["s"]
    total_attendance = db.execute("SELECT COUNT(*) c FROM attendance WHERE checked_in=1").fetchone()["c"]

    by_category = db.execute(
        "SELECT category, COUNT(*) n FROM events GROUP BY category ORDER BY n DESC"
    ).fetchall()
    max_cat = max([r["n"] for r in by_category], default=1)

    user_activity = db.execute(
        """SELECT u.name, u.role,
                  (SELECT COUNT(*) FROM reservations r WHERE r.user_id=u.id) AS res_count,
                  (SELECT COUNT(*) FROM feedback f WHERE f.user_id=u.id) AS fb_count
           FROM users u ORDER BY u.name"""
    ).fetchall()

    return render_template(
        "reports.html", total_events=total_events, total_revenue=total_revenue,
        total_attendance=total_attendance, by_category=by_category, max_cat=max_cat,
        user_activity=user_activity,
    )


# --------------------------------------------------------------------------- #
# Users & roles (Admin only)
# --------------------------------------------------------------------------- #
@app.route("/users")
@login_required
@require_permission("users", "full")
def users_page():
    db = get_db()
    users = db.execute("SELECT * FROM users ORDER BY name").fetchall()
    return render_template("users.html", users=users)


@app.route("/users/new", methods=["POST"])
@login_required
@require_permission("users", "full")
def user_new():
    db = get_db()
    name = request.form["name"].strip()
    email = request.form["email"].strip().lower()
    role = request.form["role"]
    if db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
        flash("A user with that email already exists.", "error")
        return redirect(url_for("users_page"))
    db.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?,?,?,?)",
        (name, email, generate_password_hash("changeme123"), role),
    )
    db.commit()
    flash("Account created with temporary password 'changeme123'.", "success")
    return redirect(url_for("users_page"))


@app.route("/users/<int:user_id>/role", methods=["POST"])
@login_required
@require_permission("users", "full")
def user_role(user_id):
    db = get_db()
    db.execute("UPDATE users SET role=? WHERE id=?", (request.form["role"], user_id))
    db.commit()
    flash("Role updated.", "success")
    return redirect(url_for("users_page"))


@app.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
@require_permission("users", "full")
def user_delete(user_id):
    if user_id == current_user()["id"]:
        flash("You can't remove the account you're signed in as.", "error")
        return redirect(url_for("users_page"))
    db = get_db()
    db.execute("DELETE FROM users WHERE id=?", (user_id,))
    db.commit()
    flash("User removed.", "success")
    return redirect(url_for("users_page"))


# --------------------------------------------------------------------------- #
# Notifications
# --------------------------------------------------------------------------- #
@app.route("/notifications")
@login_required
def notifications_page():
    db = get_db()
    notifications = db.execute(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC", (current_user()["id"],)
    ).fetchall()
    return render_template("notifications.html", notifications=notifications)


# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    init_db()
    app.run(debug=True)
