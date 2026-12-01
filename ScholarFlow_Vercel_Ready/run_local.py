import os
import re
import json
import time
import random
import sqlite3
import threading
import webbrowser
from datetime import datetime
from urllib.parse import urlparse, parse_qs
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DB_PATH = os.path.join(BASE_DIR, "college.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")
PORT = int(os.environ.get("PORT", "8000"))

SQL_HISTORY = []
HISTORY_LOCK = threading.Lock()
DB_LOCK = threading.Lock()

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

SQL_PRESETS = {
    "keys": {
        "title": "Primary Keys, Foreign Keys & Table Relations (DDL Metadata)",
        "sql": """SELECT 'financial_profiles' AS child_table, "from" AS fk_column, "table" AS parent_table, "to" AS pk_column, on_delete
FROM pragma_foreign_key_list('financial_profiles')
UNION ALL
SELECT 'applications', "from", "table", "to", on_delete
FROM pragma_foreign_key_list('applications')
UNION ALL
SELECT 'disbursements', "from", "table", "to", on_delete
FROM pragma_foreign_key_list('disbursements');"""
    },
    "join": {
        "title": "4-Table INNER JOIN: Disbursed Scholarships Report",
        "sql": """SELECT s.roll_no, s.student_name, s.section, s.cgpa,
       sc.scheme_name, d.amount_paid, d.payment_mode, d.transaction_ref, d.payment_date
FROM disbursements d
INNER JOIN applications a ON d.application_id = a.application_id
INNER JOIN students s ON a.roll_no = s.roll_no
INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
ORDER BY d.amount_paid DESC, s.cgpa DESC;"""
    },
    "aggregate": {
        "title": "Aggregate Functions (COUNT, SUM, AVG, GROUP BY, HAVING)",
        "sql": """SELECT sc.scheme_name, sc.provider_type,
       COUNT(a.application_id) AS total_applicants,
       COUNT(CASE WHEN a.status = 'Approved' THEN 1 END) AS approved_students,
       ROUND(AVG(s.cgpa), 2) AS avg_applicant_cgpa,
       COALESCE(SUM(d.amount_paid), 0) AS total_disbursed_inr
FROM scholarships sc
LEFT JOIN applications a ON sc.scholarship_id = a.scholarship_id
LEFT JOIN students s ON a.roll_no = s.roll_no
LEFT JOIN disbursements d ON a.application_id = d.application_id
GROUP BY sc.scholarship_id, sc.scheme_name, sc.provider_type
HAVING COUNT(a.application_id) >= 1
ORDER BY total_disbursed_inr DESC;"""
    },
    "subquery": {
        "title": "Nested Subquery: Above-Average CGPA Eligible Students Not Yet Funded",
        "sql": """SELECT s.roll_no, s.student_name, s.section, s.cgpa, fp.annual_family_income, fp.category
FROM students s
INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
WHERE s.cgpa > (SELECT AVG(cgpa) FROM students)
  AND fp.annual_family_income <= 350000
  AND s.roll_no NOT IN (
      SELECT a.roll_no FROM applications a
      INNER JOIN disbursements d ON a.application_id = d.application_id
  )
ORDER BY s.cgpa DESC;"""
    },
    "section_rank": {
        "title": "Window Function (DENSE_RANK): Top 3 Scholars per Section",
        "sql": """SELECT roll_no, student_name, section, cgpa, annual_family_income, section_rank
FROM (
    SELECT s.roll_no, s.student_name, s.section, s.cgpa, fp.annual_family_income,
           DENSE_RANK() OVER (PARTITION BY s.section ORDER BY s.cgpa DESC) AS section_rank
    FROM students s
    INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
) ranked
WHERE section_rank <= 3
ORDER BY section, section_rank;"""
    },
    "category_aid": {
        "title": "Category-Wise Financial Need & Disbursement Breakdown",
        "sql": """SELECT fp.category,
       COUNT(DISTINCT s.roll_no) AS total_students,
       ROUND(AVG(fp.annual_family_income), 0) AS avg_family_income,
       COUNT(DISTINCT a.application_id) AS applications_filed,
       COALESCE(SUM(d.amount_paid), 0) AS total_aid_received
FROM financial_profiles fp
INNER JOIN students s ON fp.roll_no = s.roll_no
LEFT JOIN applications a ON s.roll_no = a.roll_no
LEFT JOIN disbursements d ON a.application_id = d.application_id
GROUP BY fp.category
ORDER BY total_aid_received DESC;"""
    },
    "triggers": {
        "title": "Active SQL Triggers & Views Metadata (sqlite_master)",
        "sql": """SELECT type AS object_type, name AS object_name, tbl_name AS attached_table
FROM sqlite_master
WHERE type IN ('trigger', 'view')
ORDER BY type, tbl_name, name;"""
    }
}


def init_database():
    if os.path.exists(DB_PATH) and os.path.getsize(DB_PATH) > 0:
        conn = sqlite3.connect(DB_PATH)
        try:
            cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='students'")
            if cur.fetchone():
                return
        finally:
            conn.close()
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        script = f.read()
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(script)
        conn.commit()
    finally:
        conn.close()


def get_conn():
    conn = sqlite3.connect(DB_PATH, isolation_level=None, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def record_sql(label, sql, params, duration_ms, row_count, error_msg=None):
    entry = {
        "id": int(time.time() * 1000) + random.randint(0, 999),
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "label": label,
        "sql": " ".join(sql.split()),
        "params": list(params) if params else [],
        "durationMs": round(duration_ms, 2),
        "rowCount": row_count if row_count is not None else 0,
        "error": error_msg,
    }
    with HISTORY_LOCK:
        SQL_HISTORY.insert(0, entry)
        if len(SQL_HISTORY) > 60:
            SQL_HISTORY.pop()
    return entry


def exec_query(conn, label, sql, params=(), fetch=True):
    t0 = time.perf_counter()
    try:
        cur = conn.execute(sql, params)
        if fetch:
            rows = [dict(r) for r in cur.fetchall()]
            cols = [d[0] for d in (cur.description or [])]
            rc = len(rows)
        else:
            rows = []
            cols = []
            rc = cur.rowcount
        ms = (time.perf_counter() - t0) * 1000.0
        meta = record_sql(label, sql, params, ms, rc)
        return rows, cols, cur.lastrowid, rc, meta
    except Exception as e:
        ms = (time.perf_counter() - t0) * 1000.0
        record_sql(label, sql, params, ms, 0, str(e))
        raise


class ScholarFlowHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def send_json(self, status, payload):
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def serve_static(self, path):
        if path == "/" or path == "":
            rel = "index.html"
        else:
            rel = path.lstrip("/")
        full_path = os.path.normpath(os.path.join(PUBLIC_DIR, rel))
        if not full_path.startswith(PUBLIC_DIR) or not os.path.isfile(full_path):
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not Found")
            return
        ext = os.path.splitext(full_path)[1].lower()
        ctype = MIME_TYPES.get(ext, "application/octet-stream")
        with open(full_path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}

        if not path.startswith("/api/"):
            return self.serve_static(path)

        if path == "/api/sql-log":
            with HISTORY_LOCK:
                return self.send_json(200, {"logs": list(SQL_HISTORY)})

        with DB_LOCK:
            conn = get_conn()
            try:
                if path == "/api/health":
                    rows, _, _, _, _ = exec_query(
                        conn,
                        "Database Health Check",
                        """SELECT 'college.db' AS db_name,
                                  sqlite_version() AS sql_version,
                                  (SELECT COUNT(*) FROM students) AS student_count,
                                  (SELECT COUNT(*) FROM scholarships) AS scheme_count"""
                    )
                    return self.send_json(200, {"ok": True, "info": rows[0]})

                if path == "/api/dashboard":
                    kpi_rows, _, _, _, kpi_meta = exec_query(
                        conn,
                        "Dashboard KPI Aggregation",
                        """SELECT
                            (SELECT COUNT(*) FROM students) AS total_students,
                            (SELECT ROUND(AVG(cgpa), 2) FROM students) AS avg_cgpa,
                            (SELECT COUNT(*) FROM scholarships) AS total_schemes,
                            (SELECT COALESCE(SUM(total_slots), 0) FROM scholarships) AS total_slots,
                            (SELECT COALESCE(SUM(filled_slots), 0) FROM scholarships) AS filled_slots,
                            (SELECT COUNT(*) FROM applications) AS total_applications,
                            (SELECT COUNT(*) FROM applications WHERE status = 'Pending') AS pending_applications,
                            (SELECT COUNT(*) FROM applications WHERE status = 'Approved') AS approved_applications,
                            (SELECT COUNT(*) FROM applications WHERE status = 'Rejected') AS rejected_applications,
                            (SELECT COALESCE(SUM(amount_paid), 0) FROM disbursements) AS total_disbursed,
                            (SELECT COUNT(DISTINCT roll_no) FROM vw_eligible_matches) AS eligible_students"""
                    )
                    schemes, _, _, _, _ = exec_query(
                        conn,
                        "Scheme Analytics (GROUP BY View)",
                        """SELECT scholarship_id, scheme_name, provider_type, total_slots, filled_slots,
                                  total_applications, approved_count, pending_count, total_disbursed
                           FROM vw_scheme_analytics
                           ORDER BY total_disbursed DESC, scholarship_id ASC"""
                    )
                    sections, _, _, _, _ = exec_query(
                        conn,
                        "Section Performance & Income Summary",
                        """SELECT s.section,
                                  COUNT(s.roll_no) AS student_count,
                                  ROUND(AVG(s.cgpa), 2) AS avg_cgpa,
                                  ROUND(AVG(fp.annual_family_income), 0) AS avg_income,
                                  COUNT(DISTINCT a.application_id) AS applications_count
                           FROM students s
                           LEFT JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                           LEFT JOIN applications a ON s.roll_no = a.roll_no
                           GROUP BY s.section
                           ORDER BY s.section ASC"""
                    )
                    recent, _, _, _, _ = exec_query(
                        conn,
                        "Recent Disbursements (4-Table INNER JOIN)",
                        """SELECT d.disbursement_id, d.transaction_ref, d.amount_paid, d.payment_date, d.payment_mode,
                                  s.roll_no, s.student_name, sc.scheme_name
                           FROM disbursements d
                           INNER JOIN applications a ON d.application_id = a.application_id
                           INNER JOIN students s ON a.roll_no = s.roll_no
                           INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
                           ORDER BY d.payment_date DESC, d.disbursement_id DESC
                           LIMIT 6"""
                    )
                    return self.send_json(200, {
                        "kpis": kpi_rows[0],
                        "schemes": schemes,
                        "sections": sections,
                        "recentDisbursements": recent,
                        "_sql": kpi_meta
                    })

                if path == "/api/students":
                    search = qs.get("search", "").strip()
                    section = qs.get("section", "").strip()
                    category = qs.get("category", "").strip()
                    conds, params = [], []
                    if search:
                        like = f"%{search}%"
                        conds.append("(s.student_name LIKE ? OR CAST(s.roll_no AS TEXT) LIKE ?)")
                        params.extend([like, like])
                    if section:
                        conds.append("s.section = ?")
                        params.append(section)
                    if category:
                        conds.append("fp.category = ?")
                        params.append(category)
                    where = ("WHERE " + " AND ".join(conds)) if conds else ""
                    rows, _, _, _, meta = exec_query(
                        conn,
                        "List Students + Financial Profiles (LEFT JOIN)",
                        f"""SELECT s.roll_no, s.student_name, s.section, s.cgpa, s.percentage,
                                   fp.profile_id, fp.annual_family_income, fp.category,
                                   fp.income_cert_no, fp.bank_account, fp.ifsc_code,
                                   (SELECT COUNT(*) FROM applications a WHERE a.roll_no = s.roll_no) AS app_count
                            FROM students s
                            LEFT JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                            {where}
                            ORDER BY s.roll_no ASC""",
                        params
                    )
                    return self.send_json(200, {"students": rows, "_sql": meta})

                if path == "/api/scholarships":
                    rows, _, _, _, meta = exec_query(
                        conn,
                        "Fetch Scholarship Schemes (vw_scheme_analytics)",
                        "SELECT * FROM vw_scheme_analytics ORDER BY scholarship_id ASC"
                    )
                    return self.send_json(200, {"scholarships": rows, "_sql": meta})

                if path == "/api/eligibility":
                    sid = qs.get("scholarship_id", "").strip()
                    rno = qs.get("roll_no", "").strip()
                    sec = qs.get("section", "").strip()
                    unapp = qs.get("only_unapplied", "").strip()
                    conds, params = [], []
                    if sid:
                        conds.append("scholarship_id = ?")
                        params.append(int(sid))
                    if rno:
                        conds.append("roll_no = ?")
                        params.append(int(rno))
                    if sec:
                        conds.append("section = ?")
                        params.append(sec)
                    if unapp == "true":
                        conds.append("already_applied = 0")
                    where = ("WHERE " + " AND ".join(conds)) if conds else ""
                    rows, _, _, _, meta = exec_query(
                        conn,
                        "Auto-Eligibility Engine (Multi-Table JOIN View)",
                        f"""SELECT * FROM vw_eligible_matches
                            {where}
                            ORDER BY cgpa DESC, annual_family_income ASC
                            LIMIT 150""",
                        params
                    )
                    return self.send_json(200, {"matches": rows, "_sql": meta})

                if path == "/api/applications":
                    status = qs.get("status", "").strip()
                    search = qs.get("search", "").strip()
                    conds, params = [], []
                    if status:
                        conds.append("a.status = ?")
                        params.append(status)
                    if search:
                        like = f"%{search}%"
                        conds.append("(s.student_name LIKE ? OR sc.scheme_name LIKE ? OR CAST(s.roll_no AS TEXT) LIKE ?)")
                        params.extend([like, like, like])
                    where = ("WHERE " + " AND ".join(conds)) if conds else ""
                    rows, _, _, _, meta = exec_query(
                        conn,
                        "Applications Pipeline (5-Table JOIN)",
                        f"""SELECT a.application_id, a.roll_no, a.scholarship_id, a.applied_date, a.status, a.remarks,
                                   s.student_name, s.section, s.cgpa,
                                   fp.annual_family_income, fp.category,
                                   sc.scheme_name, sc.provider_type, sc.amount, sc.total_slots, sc.filled_slots,
                                   d.disbursement_id, d.transaction_ref, d.payment_date
                            FROM applications a
                            INNER JOIN students s ON a.roll_no = s.roll_no
                            LEFT JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                            INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
                            LEFT JOIN disbursements d ON a.application_id = d.application_id
                            {where}
                            ORDER BY a.application_id DESC""",
                        params
                    )
                    return self.send_json(200, {"applications": rows, "_sql": meta})

                if path == "/api/disbursements":
                    pending, _, _, _, _ = exec_query(
                        conn,
                        "Approved Applications Awaiting Payout (LEFT JOIN IS NULL)",
                        """SELECT a.application_id, a.roll_no, s.student_name, s.section,
                                  fp.bank_account, fp.ifsc_code,
                                  sc.scheme_name, sc.amount
                           FROM applications a
                           INNER JOIN students s ON a.roll_no = s.roll_no
                           INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                           INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
                           LEFT JOIN disbursements d ON a.application_id = d.application_id
                           WHERE a.status = 'Approved' AND d.disbursement_id IS NULL
                           ORDER BY a.application_id ASC"""
                    )
                    ledger, _, _, _, meta = exec_query(
                        conn,
                        "Disbursement Ledger (5-Table INNER JOIN)",
                        """SELECT d.disbursement_id, d.application_id, d.amount_paid, d.payment_date,
                                  d.transaction_ref, d.payment_mode,
                                  s.roll_no, s.student_name, s.section,
                                  fp.bank_account, fp.ifsc_code,
                                  sc.scheme_name, sc.provider_type
                           FROM disbursements d
                           INNER JOIN applications a ON d.application_id = a.application_id
                           INNER JOIN students s ON a.roll_no = s.roll_no
                           INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                           INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
                           ORDER BY d.payment_date DESC, d.disbursement_id DESC"""
                    )
                    return self.send_json(200, {"pendingPayouts": pending, "ledger": ledger, "_sql": meta})

                return self.send_json(404, {"error": "Endpoint not found"})
            except Exception as e:
                return self.send_json(500, {"error": str(e)})
            finally:
                conn.close()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self.read_json()
        except Exception:
            return self.send_json(400, {"error": "Invalid JSON body"})

        with DB_LOCK:
            conn = get_conn()
            try:
                if path == "/api/students":
                    conn.execute("BEGIN")
                    try:
                        exec_query(
                            conn,
                            "ACID Transaction: INSERT Student",
                            """INSERT INTO students (roll_no, student_name, section, cgpa, percentage)
                               VALUES (?, ?, ?, ?, ?)""",
                            (int(body["roll_no"]), body["student_name"].strip(), body["section"].strip(),
                             float(body["cgpa"]), float(body["percentage"])),
                            fetch=False
                        )
                        _, _, _, _, meta = exec_query(
                            conn,
                            "ACID Transaction: INSERT Financial Profile",
                            """INSERT INTO financial_profiles
                               (roll_no, annual_family_income, category, income_cert_no, bank_account, ifsc_code)
                               VALUES (?, ?, ?, ?, ?, ?)""",
                            (int(body["roll_no"]), float(body["annual_family_income"]), body["category"],
                             body["income_cert_no"].strip(), body["bank_account"].strip(), body["ifsc_code"].strip()),
                            fetch=False
                        )
                        conn.execute("COMMIT")
                        return self.send_json(201, {"ok": True, "_sql": meta})
                    except Exception:
                        conn.execute("ROLLBACK")
                        raise

                if path == "/api/scholarships":
                    _, _, lid, _, meta = exec_query(
                        conn,
                        "INSERT Scholarship Scheme",
                        """INSERT INTO scholarships
                           (scheme_name, provider_type, min_cgpa, max_income, amount, total_slots, deadline)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (body["scheme_name"].strip(), body["provider_type"], float(body["min_cgpa"]),
                         float(body["max_income"]), float(body["amount"]), int(body["total_slots"]), body["deadline"]),
                        fetch=False
                    )
                    return self.send_json(201, {"scholarship_id": lid, "_sql": meta})

                if path == "/api/applications":
                    roll_no = int(body["roll_no"])
                    sid = int(body["scholarship_id"])
                    remarks = (body.get("remarks") or "").strip() or "Submitted via ScholarFlow Portal"

                    rows, _, _, _, _ = exec_query(
                        conn,
                        "Eligibility Verification Check (JOIN)",
                        """SELECT s.student_name, s.cgpa, fp.annual_family_income,
                                  sc.scheme_name, sc.min_cgpa, sc.max_income
                           FROM students s
                           INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                           INNER JOIN scholarships sc ON sc.scholarship_id = ?
                           WHERE s.roll_no = ?""",
                        (sid, roll_no)
                    )
                    if not rows:
                        return self.send_json(400, {"error": "Student financial profile or scholarship scheme not found."})
                    r = rows[0]
                    if float(r["cgpa"]) < float(r["min_cgpa"]):
                        return self.send_json(400, {"error": f"Ineligible: Student CGPA ({r['cgpa']}) is below minimum cutoff ({r['min_cgpa']})."})
                    if float(r["annual_family_income"]) > float(r["max_income"]):
                        return self.send_json(400, {"error": f"Ineligible: Family income (₹{int(r['annual_family_income']):,}) exceeds scheme cap (₹{int(r['max_income']):,})."})

                    try:
                        _, _, lid, _, meta = exec_query(
                            conn,
                            "INSERT Scholarship Application",
                            "INSERT INTO applications (roll_no, scholarship_id, remarks) VALUES (?, ?, ?)",
                            (roll_no, sid, remarks),
                            fetch=False
                        )
                        return self.send_json(201, {"application_id": lid, "_sql": meta})
                    except sqlite3.IntegrityError as ie:
                        if "UNIQUE" in str(ie).upper():
                            return self.send_json(400, {"error": "Duplicate Blocked (UNIQUE Constraint): This student has already applied for this scholarship."})
                        raise

                if path == "/api/disbursements":
                    app_id = int(body["application_id"])
                    mode = body.get("payment_mode", "DBT")
                    ref = (body.get("transaction_ref") or "").strip() or f"UTR2026SCH{app_id:04d}{random.randint(100,999)}"
                    conn.execute("BEGIN IMMEDIATE")
                    try:
                        rows, _, _, _, _ = exec_query(
                            conn,
                            "ACID Transaction: Verify Approved Application",
                            """SELECT a.application_id, a.status, sc.amount
                               FROM applications a
                               INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
                               WHERE a.application_id = ?""",
                            (app_id,)
                        )
                        if not rows:
                            raise ValueError("Application not found.")
                        if rows[0]["status"] != "Approved":
                            raise ValueError("Cannot disburse funds: Application status is not Approved.")
                        _, _, lid, _, meta = exec_query(
                            conn,
                            "ACID Transaction: INSERT Disbursement & COMMIT",
                            """INSERT INTO disbursements (application_id, amount_paid, transaction_ref, payment_mode)
                               VALUES (?, ?, ?, ?)""",
                            (app_id, rows[0]["amount"], ref, mode),
                            fetch=False
                        )
                        conn.execute("COMMIT")
                        return self.send_json(201, {"disbursement_id": lid, "transaction_ref": ref, "_sql": meta})
                    except Exception:
                        conn.execute("ROLLBACK")
                        raise

                if path == "/api/sql-lab/preset":
                    preset = SQL_PRESETS.get(body.get("key", ""))
                    if not preset:
                        return self.send_json(400, {"error": "Unknown preset query."})
                    rows, cols, _, _, meta = exec_query(conn, f"SQL Lab: {preset['title']}", preset["sql"])
                    return self.send_json(200, {
                        "title": preset["title"],
                        "sql": preset["sql"],
                        "columns": cols,
                        "rows": rows,
                        "_sql": meta
                    })

                if path == "/api/sql-lab/run":
                    raw_sql = (body.get("sql") or "").strip()
                    if not raw_sql:
                        return self.send_json(400, {"error": "Please enter a SQL query."})
                    if not re.match(r"^(SELECT|WITH|EXPLAIN|PRAGMA)\b", raw_sql, re.IGNORECASE):
                        return self.send_json(400, {"error": "SQL Lab editor runs read-only SELECT / WITH / EXPLAIN / PRAGMA queries. Use the app buttons for INSERT, UPDATE, and DELETE."})
                    rows, cols, _, _, meta = exec_query(conn, "Custom SQL Lab Query", raw_sql)
                    return self.send_json(200, {"sql": raw_sql, "columns": cols, "rows": rows, "_sql": meta})

                return self.send_json(404, {"error": "Endpoint not found"})
            except sqlite3.IntegrityError as e:
                return self.send_json(400, {"error": f"SQL Constraint Violation: {e}"})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
            finally:
                conn.close()

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self.read_json()
        except Exception:
            return self.send_json(400, {"error": "Invalid JSON body"})

        with DB_LOCK:
            conn = get_conn()
            try:
                m_stu = re.fullmatch(r"/api/students/(\d+)", path)
                if m_stu:
                    roll_no = int(m_stu.group(1))
                    conn.execute("BEGIN")
                    try:
                        exec_query(
                            conn,
                            "ACID Transaction: UPDATE Student",
                            """UPDATE students SET student_name = ?, section = ?, cgpa = ?, percentage = ?
                               WHERE roll_no = ?""",
                            (body["student_name"].strip(), body["section"].strip(),
                             float(body["cgpa"]), float(body["percentage"]), roll_no),
                            fetch=False
                        )
                        _, _, _, _, meta = exec_query(
                            conn,
                            "ACID Transaction: UPSERT Financial Profile",
                            """INSERT INTO financial_profiles
                               (roll_no, annual_family_income, category, income_cert_no, bank_account, ifsc_code)
                               VALUES (?, ?, ?, ?, ?, ?)
                               ON CONFLICT(roll_no) DO UPDATE SET
                                   annual_family_income = excluded.annual_family_income,
                                   category = excluded.category,
                                   income_cert_no = excluded.income_cert_no,
                                   bank_account = excluded.bank_account,
                                   ifsc_code = excluded.ifsc_code""",
                            (roll_no, float(body["annual_family_income"]), body["category"],
                             body["income_cert_no"].strip(), body["bank_account"].strip(), body["ifsc_code"].strip()),
                            fetch=False
                        )
                        conn.execute("COMMIT")
                        return self.send_json(200, {"ok": True, "_sql": meta})
                    except Exception:
                        conn.execute("ROLLBACK")
                        raise

                m_sc = re.fullmatch(r"/api/scholarships/(\d+)", path)
                if m_sc:
                    sid = int(m_sc.group(1))
                    _, _, _, rc, meta = exec_query(
                        conn,
                        "UPDATE Scholarship Scheme",
                        """UPDATE scholarships
                           SET scheme_name = ?, provider_type = ?, min_cgpa = ?,
                               max_income = ?, amount = ?, total_slots = ?, deadline = ?
                           WHERE scholarship_id = ?""",
                        (body["scheme_name"].strip(), body["provider_type"], float(body["min_cgpa"]),
                         float(body["max_income"]), float(body["amount"]), int(body["total_slots"]),
                         body["deadline"], sid),
                        fetch=False
                    )
                    if rc == 0:
                        return self.send_json(404, {"error": "Scholarship not found"})
                    return self.send_json(200, {"ok": True, "_sql": meta})

                return self.send_json(404, {"error": "Endpoint not found"})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
            finally:
                conn.close()

    def do_PATCH(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self.read_json()
        except Exception:
            return self.send_json(400, {"error": "Invalid JSON body"})

        with DB_LOCK:
            conn = get_conn()
            try:
                m_app = re.fullmatch(r"/api/applications/(\d+)/status", path)
                if m_app:
                    app_id = int(m_app.group(1))
                    status = body["status"]
                    remarks = body.get("remarks")
                    _, _, _, rc, meta = exec_query(
                        conn,
                        f"UPDATE Application Status -> {status} (Fires Slot Trigger)",
                        """UPDATE applications
                           SET status = ?, remarks = COALESCE(?, remarks)
                           WHERE application_id = ?""",
                        (status, remarks, app_id),
                        fetch=False
                    )
                    if rc == 0:
                        return self.send_json(404, {"error": "Application not found"})
                    return self.send_json(200, {"ok": True, "_sql": meta})
                return self.send_json(404, {"error": "Endpoint not found"})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
            finally:
                conn.close()

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path

        with DB_LOCK:
            conn = get_conn()
            try:
                m_stu = re.fullmatch(r"/api/students/(\d+)", path)
                if m_stu:
                    roll_no = int(m_stu.group(1))
                    _, _, _, rc, meta = exec_query(
                        conn,
                        "DELETE Student (ON DELETE CASCADE)",
                        "DELETE FROM students WHERE roll_no = ?",
                        (roll_no,),
                        fetch=False
                    )
                    if rc == 0:
                        return self.send_json(404, {"error": "Student not found"})
                    return self.send_json(200, {"deleted_roll_no": roll_no, "_sql": meta})

                m_sc = re.fullmatch(r"/api/scholarships/(\d+)", path)
                if m_sc:
                    sid = int(m_sc.group(1))
                    _, _, _, rc, meta = exec_query(
                        conn,
                        "DELETE Scholarship Scheme",
                        "DELETE FROM scholarships WHERE scholarship_id = ?",
                        (sid,),
                        fetch=False
                    )
                    if rc == 0:
                        return self.send_json(404, {"error": "Scholarship not found"})
                    return self.send_json(200, {"deleted_scholarship_id": sid, "_sql": meta})

                m_app = re.fullmatch(r"/api/applications/(\d+)", path)
                if m_app:
                    app_id = int(m_app.group(1))
                    _, _, _, rc, meta = exec_query(
                        conn,
                        "DELETE Application (Fires Slot Sync Trigger)",
                        "DELETE FROM applications WHERE application_id = ?",
                        (app_id,),
                        fetch=False
                    )
                    if rc == 0:
                        return self.send_json(404, {"error": "Application not found"})
                    return self.send_json(200, {"deleted_application_id": app_id, "_sql": meta})

                return self.send_json(404, {"error": "Endpoint not found"})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
            finally:
                conn.close()


def main():
    init_database()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), ScholarFlowHandler)
    url = f"http://localhost:{PORT}"
    print("\n===========================================================")
    print("  ScholarFlow DBMS - Student Scholarship Management System")
    print("  B.Tech CSE Group 8 (Roll 57-64) | Zero-Setup SQLite Engine")
    print(f"  Database File : {DB_PATH}")
    print(f"  Running At    : {url}")
    print("  Press Ctrl+C to stop the server.")
    print("===========================================================\n")
    if os.environ.get("NO_BROWSER") != "1":
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
