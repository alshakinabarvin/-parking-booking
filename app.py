"""
app.py  —  CNN Smart Parking System  —  Main Flask backend
"""
from flask import (Flask, render_template, request, redirect,
                   url_for, session, jsonify, send_file, flash)
from functools import wraps
import os, uuid, datetime, io, sys

sys.path.insert(0, os.path.dirname(__file__))
from database.db import get_db, hash_pw, init_db, SLOTS, FLOOR_MAP
from model.cnn_model import detector

try:
    import openpyxl; EXCEL = True
except ImportError:
    EXCEL = False

app = Flask(__name__)
app.secret_key = "cnn_smartpark_2024"
RATE = 30   # ₹ per hour

# ── decorators ────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def w(*a,**k):
        if "uid" not in session:
            flash("Login required.","warning"); return redirect(url_for("login"))
        return f(*a,**k)
    return w

def admin_required(f):
    @wraps(f)
    def w(*a,**k):
        if session.get("role") != "admin":
            flash("Admin only.","danger"); return redirect(url_for("login"))
        return f(*a,**k)
    return w

# ── helpers ───────────────────────────────────────────────

def dur_amount(s, e):
    fmt = "%H:%M"
    try:
        d = (datetime.datetime.strptime(e,fmt)-datetime.datetime.strptime(s,fmt)).seconds/3600
        return round(d,2), round(d*RATE,2)
    except:
        return 0,0

def slot_summary():
    db = get_db()
    rows = db.execute("SELECT status,COUNT(*) c FROM slots GROUP BY status").fetchall()
    db.close()
    d = {"available":0,"occupied":0,"booked":0}
    for r in rows: d[r["status"]] = r["c"]
    d["total"] = sum(d.values())
    return d

def cnn_predict_all():
    """Return mock CNN prediction for all slots (used when no camera)."""
    db    = get_db()
    slots = db.execute("SELECT slot_id,status FROM slots").fetchall()
    db.close()
    result = {}
    for s in slots:
        result[s["slot_id"]] = {
            "status":     s["status"],
            "confidence": 97 if s["status"] == "occupied" else 94
        }
    return result

def prediction_stats():
    try:
        db   = get_db()
        hour = (datetime.datetime.now().hour+1)%24
        booked_next = db.execute("""
            SELECT COUNT(*) c FROM bookings
            WHERE status='confirmed'
            AND CAST(substr(start_time,1,2) AS INTEGER) <= ?
            AND CAST(substr(end_time,1,2)   AS INTEGER) >= ?
        """, (hour,hour)).fetchone()["c"]
        db.close()
        total = len(SLOTS)
        return {
            "predicted_occupied": booked_next,
            "predicted_available": total - booked_next,
            "confidence": 87,
            "hour": hour
        }
    except:
        return {"predicted_occupied":0,"predicted_available":len(SLOTS),"confidence":0,"hour":0}

# ── auth ──────────────────────────────────────────────────

@app.route("/")
def index():
    if "uid" not in session: return redirect(url_for("login"))
    return redirect(url_for("admin_dash") if session["role"]=="admin" else url_for("user_dash"))

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email","").strip().lower()
        pw    = request.form.get("password","").strip()
        db    = get_db()
        u     = db.execute("SELECT * FROM users WHERE email=? AND password=?",
                           (email, hash_pw(pw))).fetchone()
        db.close()
        if u:
            session.update(uid=u["id"],name=u["name"],email=u["email"],role=u["role"])
            return redirect(url_for("admin_dash") if u["role"]=="admin" else url_for("user_dash"))
        flash("Invalid email or password.","danger")
    return render_template("auth/login.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name  = request.form.get("name","").strip()
        phone = request.form.get("phone","").strip()
        email = request.form.get("email","").strip().lower()
        pw    = request.form.get("password","").strip()
        if not all([name,phone,email,pw]):
            flash("All fields required.","danger")
            return render_template("auth/register.html")
        db = get_db()
        try:
            db.execute("INSERT INTO users(name,phone,email,password) VALUES(?,?,?,?)",
                       (name,phone,email,hash_pw(pw)))
            db.commit()
            flash("Account created! Please login.","success")
            return redirect(url_for("login"))
        except:
            flash("Email already registered.","danger")
        finally:
            db.close()
    return render_template("auth/register.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("login"))

# ── user pages ────────────────────────────────────────────

@app.route("/dashboard")
@login_required
def user_dash():
    db = get_db()
    recent = db.execute(
        "SELECT * FROM bookings WHERE user_id=? ORDER BY created_at DESC LIMIT 5",
        (session["uid"],)).fetchall()
    db.close()
    return render_template("user/dashboard.html",
                           bookings=recent, summary=slot_summary(), pred=prediction_stats())

@app.route("/prebook", methods=["GET","POST"])
@login_required
def prebook():
    if request.method == "POST":
        veh   = request.form.get("vehicle_number","").strip().upper()
        slot  = request.form.get("slot_id","").strip()
        date  = request.form.get("parking_date","").strip()
        start = request.form.get("start_time","").strip()
        end   = request.form.get("end_time","").strip()
        if not all([veh,slot,date,start,end]):
            flash("All fields required.","danger")
            return redirect(url_for("prebook"))

        db = get_db()
        conflict = db.execute("""
            SELECT 1 FROM bookings
            WHERE slot_id=? AND parking_date=? AND status='confirmed'
            AND NOT (end_time<=? OR start_time>=?)
        """,(slot,date,start,end)).fetchone()
        if conflict:
            flash(f"Slot {slot} already booked for that time!","danger")
            db.close(); return redirect(url_for("prebook"))

        dur, amt = dur_amount(start, end)
        if dur <= 0:
            flash("End time must be after start time!","danger")
            db.close(); return redirect(url_for("prebook"))

        avail = len(SLOTS) - db.execute(
            "SELECT COUNT(*) c FROM bookings WHERE status='confirmed' AND parking_date=? AND NOT(end_time<=? OR start_time>=?)",
            (date,start,end)).fetchone()["c"]
        if avail <= 0:
            flash("No slots available for that time!","danger")
            db.close(); return redirect(url_for("prebook"))

        bid = "BK" + uuid.uuid4().hex[:8].upper()
        db.execute("""
            INSERT INTO bookings(booking_id,user_id,vehicle_number,slot_id,
                parking_date,start_time,end_time,duration,amount)
            VALUES(?,?,?,?,?,?,?,?,?)
        """,(bid,session["uid"],veh,slot,date,start,end,dur,amt))
        db.execute("UPDATE slots SET status='booked',updated_at=CURRENT_TIMESTAMP WHERE slot_id=?",(slot,))
        db.commit(); db.close()
        flash(f"✅ Successfully booked! Payment Amount: ₹{amt}","success")
        return redirect(url_for("user_dash"))

    db    = get_db()
    slots = db.execute("SELECT * FROM slots ORDER BY floor,slot_id").fetchall()
    db.close()
    today = datetime.date.today().isoformat()
    floors = {}
    for s in slots:
        floors.setdefault(s["floor"],[]).append(dict(s))
    return render_template("user/prebook.html", floors=floors, today=today)

@app.route("/my-bookings")
@login_required
def my_bookings():
    return redirect(url_for("user_dash"))

@app.route("/cancel/<bid>", methods=["POST"])
@login_required
def cancel(bid):
    db = get_db()
    b  = db.execute("SELECT * FROM bookings WHERE booking_id=? AND user_id=?",(bid,session["uid"])).fetchone()
    if b and b["status"]=="confirmed":
        db.execute("UPDATE bookings SET status='cancelled' WHERE booking_id=?",(bid,))
        db.execute("UPDATE slots SET status='available',updated_at=CURRENT_TIMESTAMP WHERE slot_id=?",(b["slot_id"],))
        db.commit()
        flash("Booking cancelled.","success")
    else:
        flash("Cannot cancel.","danger")
    db.close()
    return redirect(url_for("user_dash"))

# ── admin pages ───────────────────────────────────────────

@app.route("/admin")
@admin_required
def admin_dash():
    db    = get_db()
    today = datetime.date.today().isoformat()
    today_bk = db.execute("""
        SELECT b.*,u.name user_name,u.phone,u.email
        FROM bookings b JOIN users u ON b.user_id=u.id
        WHERE b.parking_date=? ORDER BY b.created_at DESC
    """,(today,)).fetchall()
    total_bk    = db.execute("SELECT COUNT(*) c FROM bookings WHERE status='confirmed'").fetchone()["c"]
    total_users = db.execute("SELECT COUNT(*) c FROM users WHERE role='user'").fetchone()["c"]
    revenue     = db.execute("SELECT COALESCE(SUM(amount),0) s FROM bookings WHERE status='confirmed'").fetchone()["s"]
    db.close()
    return render_template("admin/dashboard.html",
                           summary=slot_summary(), pred=prediction_stats(),
                           today_bk=today_bk, total_bk=total_bk,
                           total_users=total_users, revenue=revenue, today=today)

@app.route("/admin/bookings")
@admin_required
def admin_bookings():
    db = get_db()
    bookings = db.execute("""
        SELECT b.*,u.name user_name,u.phone,u.email
        FROM bookings b JOIN users u ON b.user_id=u.id
        ORDER BY b.created_at DESC
    """).fetchall()
    db.close()
    return render_template("admin/bookings.html", bookings=bookings)

@app.route("/admin/cancel/<bid>", methods=["POST"])
@admin_required
def admin_cancel(bid):
    db = get_db()
    b  = db.execute("SELECT * FROM bookings WHERE booking_id=?",(bid,)).fetchone()
    if b:
        db.execute("UPDATE bookings SET status='cancelled' WHERE booking_id=?",(bid,))
        db.execute("UPDATE slots SET status='available',updated_at=CURRENT_TIMESTAMP WHERE slot_id=?",(b["slot_id"],))
        db.commit()
        flash(f"Booking {bid} cancelled.","success")
    db.close()
    return redirect(url_for("admin_bookings"))

@app.route("/admin/slots")
@admin_required
def admin_slots():
    db    = get_db()
    slots = db.execute("SELECT * FROM slots ORDER BY floor,slot_id").fetchall()
    logs  = db.execute("SELECT * FROM cnn_logs ORDER BY logged_at DESC LIMIT 20").fetchall()
    db.close()
    floors = {}
    for s in slots:
        floors.setdefault(s["floor"],[]).append(dict(s))
    return render_template("admin/slots.html", floors=floors,
                           logs=logs, cnn_result=cnn_predict_all(),
                           summary=slot_summary())

@app.route("/admin/export")
@admin_required
def export_excel():
    if not EXCEL:
        flash("pip install openpyxl","danger")
        return redirect(url_for("admin_bookings"))
    db = get_db()
    rows = db.execute("""
        SELECT b.booking_id,u.name,u.phone,u.email,
               b.vehicle_number,b.slot_id,b.parking_date,
               b.start_time,b.end_time,b.duration,b.amount,b.status
        FROM bookings b JOIN users u ON b.user_id=u.id ORDER BY b.created_at DESC
    """).fetchall()
    db.close()

    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "Bookings"

    # Header style
    from openpyxl.styles import Font, PatternFill, Alignment
    hdr = ["Booking ID","Name","Phone","Email","Vehicle",
           "Slot","Date","Start","End","Duration(h)","Amount(₹)","Status"]
    ws.append(hdr)
    for cell in ws[1]:
        cell.font      = Font(bold=True, color="000000")
        cell.fill      = PatternFill("solid", fgColor="00D4FF")
        cell.alignment = Alignment(horizontal="center")
    for r in rows:
        ws.append(list(r))

    buf = io.BytesIO()
    wb.save(buf); buf.seek(0)
    return send_file(buf, as_attachment=True,
                     download_name=f"bookings_{datetime.date.today()}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# ── API ───────────────────────────────────────────────────

@app.route("/api/slots")
def api_slots():
    db    = get_db()
    slots = db.execute("SELECT * FROM slots ORDER BY floor,slot_id").fetchall()
    db.close()
    return jsonify([dict(s) for s in slots])

@app.route("/api/status")
def api_status():
    return jsonify({**slot_summary(), "prediction": prediction_stats()})

@app.route("/api/cnn-detect", methods=["POST"])
def api_cnn():
    import base64, numpy as np, cv2
    data    = request.get_json() or {}
    slot_id = data.get("slot_id","?")
    b64     = data.get("image","")
    try:
        img_bytes = base64.b64decode(b64.split(",")[-1])
        arr   = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        occ, conf = detector.predict(frame)
    except Exception as e:
        return jsonify({"error":str(e)}), 400

    db = get_db()
    db.execute("INSERT INTO cnn_logs(slot_id,prediction,confidence) VALUES(?,?,?)",
               (slot_id,"occupied" if occ else "empty", conf))
    if slot_id != "?":
        db.execute("UPDATE slots SET status=?,updated_at=CURRENT_TIMESTAMP WHERE slot_id=?",
                   ("occupied" if occ else "available", slot_id))
    db.commit(); db.close()

    return jsonify({"slot_id":slot_id,"occupied":bool(occ),
                    "confidence":round(conf*100,1),
                    "status":"occupied" if occ else "available"})

# ── run ───────────────────────────────────────────────────
if __name__ == "__main__":
    init_db()
    app.run(debug=True, host="0.0.0.0", port=5000)
