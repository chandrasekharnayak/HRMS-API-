from __future__ import annotations
from datetime import datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user

from ..extensions import db
from ..models import (
    User, Bed, Appointment, Department, Task,
    ROLE_ADMIN, ROLE_DOCTOR, ROLE_PATIENT, ROLE_STAFF, VALID_ROLES,
)
from ..utils.decorators import roles_required

web_bp = Blueprint("web", __name__)

@web_bp.get("/")
def home():
    return render_template("home.html")

@web_bp.get("/signup")
def signup():
    return render_template("signup.html", roles=sorted(list(VALID_ROLES)))

@web_bp.post("/signup")
def signup_post():
    full_name = request.form.get("full_name","").strip()
    email = request.form.get("email","").strip().lower()
    password = request.form.get("password","")
    role = request.form.get("role","patient")

    specialty = request.form.get("specialty","").strip() or None
    department = request.form.get("department","").strip() or None

    if not full_name or not email or not password:
        flash("All fields are required.", "danger")
        return redirect(url_for("web.signup"))
    if role not in VALID_ROLES:
        flash("Invalid role.", "danger")
        return redirect(url_for("web.signup"))
    if db.session.query(User).filter_by(email=email).first():
        flash("Email already registered. Please login.", "warning")
        return redirect(url_for("web.login"))

    # Basic role validation (teachable)
    if role == ROLE_DOCTOR and not specialty:
        flash("Doctor specialty is required.", "danger")
        return redirect(url_for("web.signup"))
    if role == ROLE_STAFF and not department:
        flash("Staff department is required.", "danger")
        return redirect(url_for("web.signup"))

    user = User(full_name=full_name, email=email, role=role, specialty=specialty, department=department)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    flash("Signup successful. Please login.", "success")
    return redirect(url_for("web.login"))

@web_bp.get("/login")
def login():
    return render_template("login.html")

@web_bp.post("/login")
def login_post():
    email = request.form.get("email","").strip().lower()
    password = request.form.get("password","")

    user = db.session.query(User).filter_by(email=email).first()
    if not user or not user.check_password(password) or not user.is_active:
        flash("Invalid credentials or user inactive.", "danger")
        return redirect(url_for("web.login"))

    login_user(user)
    return redirect(url_for("web.dashboard"))

@web_bp.get("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out.", "info")
    return redirect(url_for("web.home"))

@web_bp.get("/dashboard")
@login_required
def dashboard():
    # role-based redirect to keep UI simple for teaching
    if current_user.role == ROLE_PATIENT:
        return redirect(url_for("web.patient_dashboard"))
    if current_user.role == ROLE_DOCTOR:
        return redirect(url_for("web.doctor_dashboard"))
    if current_user.role == ROLE_STAFF:
        return redirect(url_for("web.staff_dashboard"))
    return redirect(url_for("web.admin_dashboard"))

# -------------------------
# Patient
# -------------------------
@web_bp.get("/patient")
@login_required
@roles_required(ROLE_PATIENT)
def patient_dashboard():
    beds = db.session.query(Bed).order_by(Bed.ward, Bed.bed_number).all()
    doctors = db.session.query(User).filter_by(role=ROLE_DOCTOR, is_active=True).order_by(User.full_name).all()
    my_appts = db.session.query(Appointment).filter_by(patient_id=current_user.id).order_by(Appointment.scheduled_for.desc()).all()
    return render_template("dash_patient.html", beds=beds, doctors=doctors, appts=my_appts)

@web_bp.post("/patient/book-bed")
@login_required
@roles_required(ROLE_PATIENT)
def patient_book_bed():
    bed_id = int(request.form.get("bed_id"))
    bed = db.session.get(Bed, bed_id)
    if not bed:
        flash("Bed not found.", "danger"); return redirect(url_for("web.patient_dashboard"))
    if bed.status != "available":
        flash("Bed is not available.", "warning"); return redirect(url_for("web.patient_dashboard"))
    bed.status = "occupied"
    bed.current_patient_id = current_user.id
    db.session.commit()
    flash(f"Bed booked successfully (Ward {bed.ward}, Bed {bed.bed_number}).", "success")
    return redirect(url_for("web.patient_dashboard"))

@web_bp.post("/patient/schedule-appointment")
@login_required
@roles_required(ROLE_PATIENT)
def patient_schedule_appointment():
    doctor_id = int(request.form.get("doctor_id"))
    dt_str = request.form.get("scheduled_for","")
    try:
        scheduled_for = datetime.fromisoformat(dt_str)
    except Exception:
        flash("Invalid date/time format. Use the picker.", "danger")
        return redirect(url_for("web.patient_dashboard"))

    doctor = db.session.get(User, doctor_id)
    if not doctor or doctor.role != ROLE_DOCTOR:
        flash("Invalid doctor.", "danger"); return redirect(url_for("web.patient_dashboard"))

    appt = Appointment(patient_id=current_user.id, doctor_id=doctor_id, scheduled_for=scheduled_for, status="scheduled")
    db.session.add(appt)
    db.session.commit()

    flash("Appointment scheduled.", "success")
    return redirect(url_for("web.patient_dashboard"))

@web_bp.post("/patient/cancel-appointment")
@login_required
@roles_required(ROLE_PATIENT)
def patient_cancel_appointment():
    appt_id = int(request.form.get("appt_id"))
    appt = db.session.get(Appointment, appt_id)
    if not appt or appt.patient_id != current_user.id:
        flash("Appointment not found.", "danger"); return redirect(url_for("web.patient_dashboard"))
    appt.status = "cancelled"
    db.session.commit()
    flash("Appointment cancelled.", "info")
    return redirect(url_for("web.patient_dashboard"))

# -------------------------
# Doctor
# -------------------------
@web_bp.get("/doctor")
@login_required
@roles_required(ROLE_DOCTOR)
def doctor_dashboard():
    appts = db.session.query(Appointment).filter_by(doctor_id=current_user.id).order_by(Appointment.scheduled_for.desc()).all()
    return render_template("dash_doctor.html", appts=appts)

@web_bp.post("/doctor/update-appointment")
@login_required
@roles_required(ROLE_DOCTOR)
def doctor_update_appointment():
    appt_id = int(request.form.get("appt_id"))
    status = request.form.get("status","scheduled")
    notes = request.form.get("notes","").strip() or None

    appt = db.session.get(Appointment, appt_id)
    if not appt or appt.doctor_id != current_user.id:
        flash("Appointment not found.", "danger"); return redirect(url_for("web.doctor_dashboard"))
    appt.status = status
    appt.notes = notes
    db.session.commit()
    flash("Appointment updated.", "success")
    return redirect(url_for("web.doctor_dashboard"))

# -------------------------
# Staff
# -------------------------
@web_bp.get("/staff")
@login_required
@roles_required(ROLE_STAFF)
def staff_dashboard():
    depts = db.session.query(Department).order_by(Department.name).all()
    beds = db.session.query(Bed).order_by(Bed.ward, Bed.bed_number).all()
    tasks = db.session.query(Task).order_by(Task.created_at.desc()).limit(50).all()
    return render_template("dash_staff.html", depts=depts, beds=beds, tasks=tasks)

@web_bp.post("/staff/update-bed")
@login_required
@roles_required(ROLE_STAFF)
def staff_update_bed():
    bed_id = int(request.form.get("bed_id"))
    status = request.form.get("status","available")
    bed = db.session.get(Bed, bed_id)
    if not bed:
        flash("Bed not found.", "danger"); return redirect(url_for("web.staff_dashboard"))
    # staff can mark bed maintenance, and release if occupied
    bed.status = status
    if status != "occupied":
        bed.current_patient_id = None
    db.session.commit()
    flash("Bed updated.", "success")
    return redirect(url_for("web.staff_dashboard"))

@web_bp.post("/staff/create-task")
@login_required
@roles_required(ROLE_STAFF)
def staff_create_task():
    department_id = int(request.form.get("department_id"))
    title = request.form.get("title","").strip()
    details = request.form.get("details","").strip() or None

    if not title:
        flash("Task title required.", "danger"); return redirect(url_for("web.staff_dashboard"))

    dept = db.session.get(Department, department_id)
    if not dept:
        flash("Department not found.", "danger"); return redirect(url_for("web.staff_dashboard"))

    task = Task(department_id=department_id, title=title, details=details, status="open", created_by_id=current_user.id)
    db.session.add(task)
    db.session.commit()
    flash("Task created.", "success")
    return redirect(url_for("web.staff_dashboard"))

# -------------------------
# Admin
# -------------------------
@web_bp.get("/admin")
@login_required
@roles_required(ROLE_ADMIN)
def admin_dashboard():
    users = db.session.query(User).order_by(User.created_at.desc()).limit(25).all()
    beds = db.session.query(Bed).order_by(Bed.ward, Bed.bed_number).limit(25).all()
    depts = db.session.query(Department).order_by(Department.name).limit(25).all()
    stats = {
        "users": db.session.query(User).count(),
        "beds": db.session.query(Bed).count(),
        "appointments": db.session.query(Appointment).count(),
        "departments": db.session.query(Department).count(),
        "tasks": db.session.query(Task).count(),
    }
    return render_template("dash_admin.html", users=users, beds=beds, depts=depts, stats=stats)

@web_bp.post("/admin/create-bed")
@login_required
@roles_required(ROLE_ADMIN)
def admin_create_bed():
    ward = request.form.get("ward","General").strip() or "General"
    bed_number = request.form.get("bed_number","").strip()
    if not bed_number:
        flash("Bed number required.", "danger"); return redirect(url_for("web.admin_dashboard"))
    bed = Bed(ward=ward, bed_number=bed_number, status="available")
    db.session.add(bed)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        flash("Bed already exists for that ward/number.", "warning")
        return redirect(url_for("web.admin_dashboard"))
    flash("Bed created.", "success")
    return redirect(url_for("web.admin_dashboard"))

@web_bp.post("/admin/create-department")
@login_required
@roles_required(ROLE_ADMIN)
def admin_create_department():
    name = request.form.get("name","").strip()
    description = request.form.get("description","").strip() or None
    if not name:
        flash("Department name required.", "danger"); return redirect(url_for("web.admin_dashboard"))
    dept = Department(name=name, description=description)
    db.session.add(dept)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        flash("Department already exists.", "warning")
        return redirect(url_for("web.admin_dashboard"))
    flash("Department created.", "success")
    return redirect(url_for("web.admin_dashboard"))

@web_bp.post("/admin/toggle-user")
@login_required
@roles_required(ROLE_ADMIN)
def admin_toggle_user():
    user_id = int(request.form.get("user_id"))
    user = db.session.get(User, user_id)
    if not user:
        flash("User not found.", "danger"); return redirect(url_for("web.admin_dashboard"))
    if user.id == current_user.id:
        flash("You cannot deactivate yourself.", "warning"); return redirect(url_for("web.admin_dashboard"))
    user.is_active = not user.is_active
    db.session.commit()
    flash("User status updated.", "success")
    return redirect(url_for("web.admin_dashboard"))
