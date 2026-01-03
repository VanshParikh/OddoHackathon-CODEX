from flask import Flask, request, jsonify, session
from flask_cors import CORS
import mysql.connector
from datetime import datetime, timedelta

# ---------------- APP SETUP ----------------
app = Flask(__name__)
app.secret_key = "dayflow_secret_key"

# Allow frontend on different laptop / ngrok
CORS(app, supports_credentials=True)

# ---------------- DATABASE CONNECTION ----------------
db = mysql.connector.connect(
    host="10.98.235.70",        # CHANGE if MySQL IP changes
    user="dayflow_user",
    password="Ayan3377@",
    database="dayflow_hrms",
    port=3306
)

db.autocommit = True
cursor = db.cursor(dictionary=True)

# ---------------- LOGIN ----------------
@app.route("/login", methods=["POST"])
def login():
    data = request.json

    cursor.execute(
        """
        SELECT 
            user_id AS id,
            full_name AS name,
            role
        FROM users
        WHERE email = %s
        """,
        (data["email"],)
    )

    user = cursor.fetchone()

    if user:
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        return jsonify({"message": "Login successful", "user": user})

    return jsonify({"message": "Invalid credentials"}), 401


# ---------------- LOGOUT ----------------
@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out"})


# ---------------- PROFILE ----------------
@app.route("/profile", methods=["GET"])
def profile():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    cursor.execute(
        """
        SELECT 
            user_id AS id,
            full_name AS name,
            email,
            role,
            department
        FROM users
        WHERE user_id = %s
        """,
        (session["user_id"],)
    )

    return jsonify(cursor.fetchone())


# ---------------- ATTENDANCE CHECK-IN ----------------
@app.route("/attendance/checkin", methods=["POST"])
def checkin():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    cursor.execute(
        """
        INSERT INTO attendance (user_id, check_in, date)
        VALUES (%s, %s, CURDATE())
        """,
        (session["user_id"], datetime.now())
    )

    return jsonify({"message": "Checked in"})


# ---------------- ATTENDANCE CHECK-OUT ----------------
@app.route("/attendance/checkout", methods=["POST"])
def checkout():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    cursor.execute(
        """
        UPDATE attendance
        SET check_out = %s
        WHERE user_id = %s AND date = CURDATE()
        """,
        (datetime.now(), session["user_id"])
    )

    return jsonify({"message": "Checked out"})


# ---------------- VIEW ATTENDANCE ----------------
@app.route("/attendance/view", methods=["GET"])
def view_attendance():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    if session["role"].lower() == "hr":
        cursor.execute("SELECT * FROM attendance")
    else:
        cursor.execute(
            "SELECT * FROM attendance WHERE user_id = %s",
            (session["user_id"],)
        )

    return jsonify(cursor.fetchall())


# ---------------- APPLY LEAVE ----------------
@app.route("/leave/apply", methods=["POST"])
def apply_leave():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    data = request.json

    cursor.execute(
        """
        INSERT INTO leaves (user_id, start_date, end_date, reason, status)
        VALUES (%s, %s, %s, %s, 'pending')
        """,
        (session["user_id"], data["start_date"], data["end_date"], data["reason"])
    )

    return jsonify({"message": "Leave applied"})


# ---------------- APPROVE / REJECT LEAVE ----------------
@app.route("/leave/action", methods=["POST"])
def leave_action():
    if "user_id" not in session or session["role"].lower() != "hr":
        return jsonify({"error": "Unauthorized"}), 403

    data = request.json

    cursor.execute(
        """
        UPDATE leaves
        SET status = %s
        WHERE leave_id = %s
        """,
        (data["status"], data["leave_id"])
    )

    return jsonify({"message": "Leave updated"})


# ---------------- PAYROLL VIEW ----------------
@app.route("/payroll/view", methods=["GET"])
def payroll_view():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    cursor.execute(
        "SELECT salary FROM payroll WHERE user_id = %s",
        (session["user_id"],)
    )

    return jsonify(cursor.fetchone())


# ---------------- PAYROLL UPDATE ----------------
@app.route("/payroll/update", methods=["POST"])
def payroll_update():
    if "user_id" not in session or session["role"].lower() != "hr":
        return jsonify({"error": "Unauthorized"}), 403

    data = request.json

    cursor.execute(
        """
        UPDATE payroll
        SET salary = %s
        WHERE user_id = %s
        """,
        (data["salary"], data["user_id"])
    )

    return jsonify({"message": "Salary updated"})


# ---------------- REPORTS ----------------
@app.route("/report/attendance", methods=["GET"])
def attendance_report():
    if "user_id" not in session or session["role"].lower() != "hr":
        return jsonify({"error": "Unauthorized"}), 403

    cursor.execute(
        """
        SELECT user_id, COUNT(*) AS days_present
        FROM attendance
        GROUP BY user_id
        """
    )

    return jsonify(cursor.fetchall())


@app.route("/report/leave", methods=["GET"])
def leave_report():
    if "user_id" not in session or session["role"].lower() != "hr":
        return jsonify({"error": "Unauthorized"}), 403

    cursor.execute(
        """
        SELECT status, COUNT(*) AS count
        FROM leaves
        GROUP BY status
        """
    )

    return jsonify(cursor.fetchall())


# ---------------- AI INSIGHT ----------------
@app.route("/ai/insight/<int:user_id>", methods=["GET"])
def workforce_insight(user_id):
    today = datetime.now().date()

    cursor.execute(
        """
        SELECT COUNT(*) AS absent_days
        FROM attendance
        WHERE user_id = %s
          AND date >= %s
          AND check_in IS NULL
        """,
        (user_id, today - timedelta(days=7))
    )
    absent = cursor.fetchone()["absent_days"]

    cursor.execute(
        """
        SELECT COUNT(*) AS late_days
        FROM attendance
        WHERE user_id = %s
          AND TIME(check_in) > '10:30:00'
        """,
        (user_id,)
    )
    late = cursor.fetchone()["late_days"]

    cursor.execute(
        """
        SELECT COUNT(*) AS leaves
        FROM leaves
        WHERE user_id = %s
          AND start_date >= %s
        """,
        (user_id, today - timedelta(days=30))
    )
    leaves = cursor.fetchone()["leaves"]

    if absent >= 3:
        risk = "HIGH"
    elif late >= 3 or leaves >= 4:
        risk = "MEDIUM"
    else:
        risk = "LOW"

    return jsonify({
        "user_id": user_id,
        "risk": risk,
        "absent_days": absent,
        "late_days": late,
        "leave_requests": leaves
    })


# ---------------- RUN SERVER ----------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
