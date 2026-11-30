import os, secrets
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, request, jsonify, render_template, redirect, url_for, session, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))
db_url = os.environ.get("DATABASE_URL", "sqlite:///ecg_demo.db")
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH", "")
DEVICE_API_KEY = os.environ.get("DEVICE_API_KEY", "")

class Patient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    age = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Exam(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.id"), nullable=False)
    started_at = db.Column(db.DateTime, default=datetime.utcnow)
    ended_at = db.Column(db.DateTime)
    status = db.Column(db.String(20), default="running")
    patient = db.relationship("Patient", backref="exams")
    samples = db.relationship("Sample", backref="exam", cascade="all, delete-orphan")

class Sample(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exam.id"), nullable=False, index=True)
    ts_ms = db.Column(db.Integer, nullable=False)
    ecg = db.Column(db.Float, nullable=False)
    bpm = db.Column(db.Float)

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

@app.before_request
def initialize_db():
    if not getattr(app, "_db_ready", False):
        db.create_all()
        app._db_ready = True

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = request.form.get("username", "")
        password = request.form.get("password", "")
        if not ADMIN_PASSWORD_HASH:
            flash("Admin belum dikonfigurasi. Atur ADMIN_PASSWORD_HASH pada environment hosting.", "error")
        elif user == ADMIN_USER and check_password_hash(ADMIN_PASSWORD_HASH, password):
            session["logged_in"] = True
            return redirect(url_for("dashboard"))
        else:
            flash("Username atau password salah.", "error")
    return render_template("login.html")

@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.get("/")
@login_required
def dashboard():
    patients = Patient.query.order_by(Patient.created_at.desc()).all()
    exams = Exam.query.order_by(Exam.started_at.desc()).limit(12).all()
    return render_template("index.html", patients=patients, exams=exams)

@app.post("/patients")
@login_required
def add_patient():
    code = request.form.get("code", "").strip()
    name = request.form.get("name", "").strip()
    age = request.form.get("age", "").strip()
    if not code or not name:
        flash("Kode dan nama wajib diisi.", "error")
    elif Patient.query.filter_by(code=code).first():
        flash("Kode pasien sudah digunakan.", "error")
    else:
        db.session.add(Patient(code=code, name=name, age=int(age) if age.isdigit() else None))
        db.session.commit()
        flash("Data demo berhasil ditambahkan.", "success")
    return redirect(url_for("dashboard"))

@app.post("/exams/start")
@login_required
def start_exam():
    patient = db.session.get(Patient, int(request.form["patient_id"]))
    if patient:
        exam = Exam(patient_id=patient.id)
        db.session.add(exam)
        db.session.commit()
        flash(f"Sesi demo #{exam.id} dimulai.", "success")
    return redirect(url_for("dashboard"))

@app.post("/api/ecg/batch")
def receive_batch():
    if not DEVICE_API_KEY or request.headers.get("X-Device-Key") != DEVICE_API_KEY:
        return jsonify(error="unauthorized"), 401
    payload = request.get_json(silent=True) or {}
    exam_id = payload.get("exam_id")
    samples = payload.get("samples", [])
    exam = db.session.get(Exam, int(exam_id)) if str(exam_id).isdigit() else None
    if not exam or exam.status != "running":
        return jsonify(error="no_active_exam"), 409
    if not isinstance(samples, list) or len(samples) > 100:
        return jsonify(error="invalid_batch"), 400
    for item in samples:
        try:
            ts = int(item["t"])
            ecg = float(item["ecg"])
            bpm = float(item["bpm"]) if item.get("bpm") is not None else None
            db.session.add(Sample(exam_id=exam.id, ts_ms=ts, ecg=ecg, bpm=bpm))
        except (KeyError, TypeError, ValueError):
            continue
    db.session.commit()
    return jsonify(ok=True, received=len(samples))

@app.post("/api/exams/<int:exam_id>/finish")
@login_required
def finish_exam(exam_id):
    exam = db.session.get(Exam, exam_id)
    if exam:
        exam.status = "finished"
        exam.ended_at = datetime.utcnow()
        db.session.commit()
    return redirect(url_for("dashboard"))

@app.get("/api/live/<int:exam_id>")
@login_required
def live_data(exam_id):
    rows = Sample.query.filter_by(exam_id=exam_id).order_by(Sample.id.desc()).limit(400).all()
    rows.reverse()
    bpm_values = [x.bpm for x in rows if x.bpm and x.bpm > 0]
    return jsonify(samples=[{"t": x.ts_ms, "ecg": x.ecg, "bpm": x.bpm} for x in rows],
                   average=round(sum(bpm_values)/len(bpm_values), 1) if bpm_values else None,
                   minimum=min(bpm_values) if bpm_values else None,
                   maximum=max(bpm_values) if bpm_values else None)

@app.get("/exam/<int:exam_id>/pdf")
@login_required
def report_pdf(exam_id):
    exam = db.session.get(Exam, exam_id)
    if not exam:
        return "Sesi tidak ditemukan", 404
    rows = Sample.query.filter_by(exam_id=exam.id).all()
    bpms = [x.bpm for x in rows if x.bpm and x.bpm > 0]
    buf = BytesIO()
    p = canvas.Canvas(buf, pagesize=A4)
    p.setTitle(f"Laporan ECG Demo {exam.id}")
    p.setFont("Helvetica-Bold", 16); p.drawString(50, 800, "LAPORAN PEMERIKSAAN ECG - DEMO")
    p.setFont("Helvetica", 10)
    p.drawString(50, 770, f"ID sesi: {exam.id}")
    p.drawString(50, 752, f"Pasien demo: {exam.patient.code} - {exam.patient.name}")
    p.drawString(50, 734, f"Waktu mulai: {exam.started_at}")
    p.drawString(50, 716, f"Status: {exam.status}")
    p.drawString(50, 680, f"Jumlah sampel: {len(rows)}")
    p.drawString(50, 662, f"Rata-rata BPM: {round(sum(bpms)/len(bpms),1) if bpms else '-'}")
    p.drawString(50, 644, f"BPM minimum: {min(bpms) if bpms else '-'}")
    p.drawString(50, 626, f"BPM maksimum: {max(bpms) if bpms else '-'}")
    p.setFont("Helvetica-Oblique", 9)
    p.drawString(50, 590, "Data ini hanya untuk demonstrasi/prototipe, bukan hasil diagnosis medis.")
    p.save(); buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=f"ECG_Demo_{exam.id}.pdf", mimetype="application/pdf")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
