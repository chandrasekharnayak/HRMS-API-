from __future__ import annotations
from flask import Blueprint, jsonify, request

from flask_jwt_extended import (
    create_access_token, jwt_required, get_jwt_identity
)

from ..extensions import db
from ..models import (
    User, Bed, Appointment, Department, Task, AuditLog,
    ROLE_ADMIN, ROLE_DOCTOR, ROLE_PATIENT, ROLE_STAFF, VALID_ROLES
)

api_bp = Blueprint("api", __name__)

def json_error(message: str, status: int = 400, **extra):
    payload = {"error": message, **extra}
    return jsonify(payload), status

def require_role(user: User, *roles):
    if user.role not in roles:
        return False
    return True

def current_api_user() -> User:
    user_id = get_jwt_identity()
    return db.session.get(User, int(user_id))

def log(actor_id, action, entity, entity_id=None, meta=None):
    db.session.add(AuditLog(actor_user_id=actor_id, action=action, entity=entity, entity_id=entity_id, meta=meta))
    db.session.commit()

@api_bp.get("/")
def api_index():
    return jsonify({
        "name": "HRMS Dummy API",
        "version": "1.0",
        "auth": {
            "register": "POST /api/auth/register",
            "login": "POST /api/auth/login",
            "me": "GET /api/me (Bearer token)"
        },
        "resources": {
            "users": "/api/users (admin)",
            "beds": "/api/beds",
            "appointments": "/api/appointments",
            "departments": "/api/departments",
            "tasks": "/api/tasks",
            "audit_logs": "/api/audit-logs (admin)"
        }
    })

# -------------------------
# Auth
# -------------------------
@api_bp.post("/auth/register")
def api_register():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = (data.get("role") or ROLE_PATIENT).strip()

    specialty = (data.get("specialty") or "").strip() or None
    department = (data.get("department") or "").strip() or None

    if not full_name or not email or not password:
        return json_error("full_name, email, password are required", 400)
    if role not in VALID_ROLES:
        return json_error("Invalid role", 400, valid_roles=sorted(list(VALID_ROLES)))

    if db.session.query(User).filter_by(email=email).first():
        return json_error("Email already registered", 409)

    if role == ROLE_DOCTOR and not specialty:
        return json_error("Doctor specialty is required", 400)
    if role == ROLE_STAFF and not department:
        return json_error("Staff department is required", 400)

    user = User(full_name=full_name, email=email, role=role, specialty=specialty, department=department)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    return jsonify({"message": "registered", "user": user.to_dict()}), 201

@api_bp.post("/auth/login")
def api_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    user = db.session.query(User).filter_by(email=email).first()
    if not user or not user.check_password(password) or not user.is_active:
        return json_error("Invalid credentials or user inactive", 401)

    token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
    return jsonify({"access_token": token, "user": user.to_dict()}), 200

@api_bp.get("/me")
@jwt_required()
def api_me():
    user = current_api_user()
    if not user or not user.is_active:
        return json_error("User not found or inactive", 401)
    return jsonify({"user": user.to_dict()})

# -------------------------
# Users (Admin only)
# -------------------------
@api_bp.get("/users")
@jwt_required()
def api_list_users():
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN):
        return json_error("Forbidden", 403)
    users = db.session.query(User).order_by(User.created_at.desc()).all()
    return jsonify({"items": [u.to_dict() for u in users]})

@api_bp.post("/users")
@jwt_required()
def api_create_user():
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN):
        return json_error("Forbidden", 403)

    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or "Temp@123"
    role = (data.get("role") or ROLE_PATIENT).strip()

    specialty = (data.get("specialty") or "").strip() or None
    department = (data.get("department") or "").strip() or None

    if not full_name or not email:
        return json_error("full_name and email are required", 400)
    if role not in VALID_ROLES:
        return json_error("Invalid role", 400)

    if db.session.query(User).filter_by(email=email).first():
        return json_error("Email already registered", 409)

    if role == ROLE_DOCTOR and not specialty:
        return json_error("Doctor specialty is required", 400)
    if role == ROLE_STAFF and not department:
        return json_error("Staff department is required", 400)

    new_user = User(full_name=full_name, email=email, role=role, specialty=specialty, department=department)
    new_user.set_password(password)
    db.session.add(new_user)
    db.session.commit()

    log(user.id, "create", "user", new_user.id, meta=f"role={role}")
    return jsonify({"message": "created", "user": new_user.to_dict()}), 201

@api_bp.get("/users/<int:user_id>")
@jwt_required()
def api_get_user(user_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN):
        return json_error("Forbidden", 403)
    target = db.session.get(User, user_id)
    if not target:
        return json_error("Not found", 404)
    return jsonify({"user": target.to_dict()})

@api_bp.put("/users/<int:user_id>")
@jwt_required()
def api_update_user(user_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN):
        return json_error("Forbidden", 403)

    target = db.session.get(User, user_id)
    if not target:
        return json_error("Not found", 404)

    data = request.get_json(silent=True) or {}

    # Teach partial updates with PUT by accepting any field:
    for field in ["full_name", "role", "specialty", "department", "is_active"]:
        if field in data:
            setattr(target, field, data[field])

    # Optional password reset
    if "password" in data and data["password"]:
        target.set_password(data["password"])

    if target.role not in VALID_ROLES:
        return json_error("Invalid role", 400)

    db.session.commit()
    log(user.id, "update", "user", target.id)
    return jsonify({"message": "updated", "user": target.to_dict()})

@api_bp.delete("/users/<int:user_id>")
@jwt_required()
def api_delete_user(user_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN):
        return json_error("Forbidden", 403)
    target = db.session.get(User, user_id)
    if not target:
        return json_error("Not found", 404)
    if target.id == user.id:
        return json_error("Cannot delete yourself", 400)

    db.session.delete(target)
    db.session.commit()
    log(user.id, "delete", "user", user_id)
    return jsonify({"message": "deleted"})

# -------------------------
# Beds
# -------------------------
@api_bp.get("/beds")
@jwt_required()
def api_list_beds():
    user = current_api_user()
    beds = db.session.query(Bed).order_by(Bed.ward, Bed.bed_number).all()
    return jsonify({"items": [b.to_dict() for b in beds]})

@api_bp.post("/beds")
@jwt_required()
def api_create_bed():
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Forbidden", 403)
    data = request.get_json(silent=True) or {}
    ward = (data.get("ward") or "General").strip() or "General"
    bed_number = (data.get("bed_number") or "").strip()
    status = (data.get("status") or "available").strip()

    if not bed_number:
        return json_error("bed_number is required", 400)

    bed = Bed(ward=ward, bed_number=bed_number, status=status)
    db.session.add(bed)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return json_error("Bed already exists for ward/bed_number", 409)

    log(user.id, "create", "bed", bed.id)
    return jsonify({"message": "created", "bed": bed.to_dict()}), 201

@api_bp.get("/beds/<int:bed_id>")
@jwt_required()
def api_get_bed(bed_id: int):
    bed = db.session.get(Bed, bed_id)
    if not bed:
        return json_error("Not found", 404)
    return jsonify({"bed": bed.to_dict()})

@api_bp.put("/beds/<int:bed_id>")
@jwt_required()
def api_update_bed(bed_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Forbidden", 403)
    bed = db.session.get(Bed, bed_id)
    if not bed:
        return json_error("Not found", 404)

    data = request.get_json(silent=True) or {}
    for field in ["ward", "bed_number", "status"]:
        if field in data:
            setattr(bed, field, data[field])

    # If bed status changes away from occupied, clear current_patient_id
    if bed.status != "occupied":
        bed.current_patient_id = None

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return json_error("Duplicate ward/bed_number", 409)

    log(user.id, "update", "bed", bed.id)
    return jsonify({"message": "updated", "bed": bed.to_dict()})

@api_bp.delete("/beds/<int:bed_id>")
@jwt_required()
def api_delete_bed(bed_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN):
        return json_error("Forbidden", 403)
    bed = db.session.get(Bed, bed_id)
    if not bed:
        return json_error("Not found", 404)
    db.session.delete(bed)
    db.session.commit()
    log(user.id, "delete", "bed", bed_id)
    return jsonify({"message": "deleted"})

@api_bp.post("/beds/<int:bed_id>/book")
@jwt_required()
def api_book_bed(bed_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_PATIENT):
        return json_error("Only patients can book beds", 403)
    bed = db.session.get(Bed, bed_id)
    if not bed:
        return json_error("Not found", 404)
    if bed.status != "available":
        return json_error("Bed is not available", 409, status=bed.status)

    bed.status = "occupied"
    bed.current_patient_id = user.id
    db.session.commit()
    log(user.id, "book", "bed", bed.id)
    return jsonify({"message": "booked", "bed": bed.to_dict()}), 200

@api_bp.post("/beds/<int:bed_id>/release")
@jwt_required()
def api_release_bed(bed_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Forbidden", 403)
    bed = db.session.get(Bed, bed_id)
    if not bed:
        return json_error("Not found", 404)

    bed.status = "available"
    bed.current_patient_id = None
    db.session.commit()
    log(user.id, "release", "bed", bed.id)
    return jsonify({"message": "released", "bed": bed.to_dict()}), 200

# -------------------------
# Appointments
# -------------------------
@api_bp.get("/appointments")
@jwt_required()
def api_list_appointments():
    user = current_api_user()
    q = db.session.query(Appointment).order_by(Appointment.scheduled_for.desc())

    # role-based filtering
    if user.role == ROLE_PATIENT:
        q = q.filter_by(patient_id=user.id)
    elif user.role == ROLE_DOCTOR:
        q = q.filter_by(doctor_id=user.id)
    elif user.role in (ROLE_ADMIN, ROLE_STAFF):
        pass
    else:
        return json_error("Forbidden", 403)

    items = q.all()
    return jsonify({"items": [a.to_dict() for a in items]})

@api_bp.post("/appointments")
@jwt_required()
def api_create_appointment():
    user = current_api_user()
    if not require_role(user, ROLE_PATIENT, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Forbidden", 403)

    data = request.get_json(silent=True) or {}
    patient_id = data.get("patient_id") or user.id
    doctor_id = data.get("doctor_id")
    scheduled_for = data.get("scheduled_for")

    if not doctor_id or not scheduled_for:
        return json_error("doctor_id and scheduled_for are required", 400)

    # Only admin/staff can create appointment for another patient
    if patient_id != user.id and not require_role(user, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Cannot create appointment for other patients", 403)

    patient = db.session.get(User, int(patient_id))
    doctor = db.session.get(User, int(doctor_id))
    if not patient or patient.role != ROLE_PATIENT:
        return json_error("Invalid patient_id", 400)
    if not doctor or doctor.role != ROLE_DOCTOR:
        return json_error("Invalid doctor_id", 400)

    from datetime import datetime
    try:
        dt = datetime.fromisoformat(scheduled_for)
    except Exception:
        return json_error("scheduled_for must be ISO format (YYYY-MM-DDTHH:MM:SS)", 400)

    appt = Appointment(patient_id=patient.id, doctor_id=doctor.id, scheduled_for=dt, status="scheduled")
    db.session.add(appt)
    db.session.commit()
    log(user.id, "create", "appointment", appt.id, meta=f"patient={patient.id},doctor={doctor.id}")
    return jsonify({"message": "created", "appointment": appt.to_dict()}), 201

@api_bp.get("/appointments/<int:appt_id>")
@jwt_required()
def api_get_appointment(appt_id: int):
    user = current_api_user()
    appt = db.session.get(Appointment, appt_id)
    if not appt:
        return json_error("Not found", 404)

    # ownership check
    if user.role == ROLE_PATIENT and appt.patient_id != user.id:
        return json_error("Forbidden", 403)
    if user.role == ROLE_DOCTOR and appt.doctor_id != user.id:
        return json_error("Forbidden", 403)

    return jsonify({"appointment": appt.to_dict()})

@api_bp.put("/appointments/<int:appt_id>")
@jwt_required()
def api_update_appointment(appt_id: int):
    user = current_api_user()
    appt = db.session.get(Appointment, appt_id)
    if not appt:
        return json_error("Not found", 404)

    data = request.get_json(silent=True) or {}

    # Role rules:
    # - Doctor can update status/notes for their appointments
    # - Patient can cancel their appointment
    # - Admin/Staff can update anything
    if user.role == ROLE_DOCTOR:
        if appt.doctor_id != user.id:
            return json_error("Forbidden", 403)
        for field in ["status", "notes"]:
            if field in data:
                setattr(appt, field, data[field])

    elif user.role == ROLE_PATIENT:
        if appt.patient_id != user.id:
            return json_error("Forbidden", 403)
        if data.get("status") not in ("cancelled", None):
            return json_error("Patients can only cancel (status=cancelled)", 403)
        appt.status = "cancelled"

    elif user.role in (ROLE_ADMIN, ROLE_STAFF):
        for field in ["scheduled_for", "status", "notes", "patient_id", "doctor_id"]:
            if field in data:
                setattr(appt, field, data[field])
        if "scheduled_for" in data:
            from datetime import datetime
            try:
                appt.scheduled_for = datetime.fromisoformat(data["scheduled_for"])
            except Exception:
                return json_error("scheduled_for must be ISO format", 400)
    else:
        return json_error("Forbidden", 403)

    db.session.commit()
    log(user.id, "update", "appointment", appt.id)
    return jsonify({"message": "updated", "appointment": appt.to_dict()})

@api_bp.delete("/appointments/<int:appt_id>")
@jwt_required()
def api_delete_appointment(appt_id: int):
    user = current_api_user()
    appt = db.session.get(Appointment, appt_id)
    if not appt:
        return json_error("Not found", 404)

    # allow admin to delete, patient can delete own cancelled appointment for testing
    if user.role == ROLE_ADMIN:
        pass
    elif user.role == ROLE_PATIENT and appt.patient_id == user.id and appt.status == "cancelled":
        pass
    else:
        return json_error("Forbidden", 403)

    db.session.delete(appt)
    db.session.commit()
    log(user.id, "delete", "appointment", appt_id)
    return jsonify({"message": "deleted"})

# -------------------------
# Departments (Admin/Staff)
# -------------------------
@api_bp.get("/departments")
@jwt_required()
def api_list_departments():
    depts = db.session.query(Department).order_by(Department.name).all()
    return jsonify({"items": [d.to_dict() for d in depts]})

@api_bp.post("/departments")
@jwt_required()
def api_create_department():
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Forbidden", 403)
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    description = (data.get("description") or "").strip() or None
    if not name:
        return json_error("name is required", 400)
    dept = Department(name=name, description=description)
    db.session.add(dept)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return json_error("Department already exists", 409)
    log(user.id, "create", "department", dept.id)
    return jsonify({"message": "created", "department": dept.to_dict()}), 201

@api_bp.get("/departments/<int:dept_id>")
@jwt_required()
def api_get_department(dept_id: int):
    dept = db.session.get(Department, dept_id)
    if not dept:
        return json_error("Not found", 404)
    return jsonify({"department": dept.to_dict()})

@api_bp.put("/departments/<int:dept_id>")
@jwt_required()
def api_update_department(dept_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Forbidden", 403)
    dept = db.session.get(Department, dept_id)
    if not dept:
        return json_error("Not found", 404)
    data = request.get_json(silent=True) or {}
    for field in ["name", "description"]:
        if field in data:
            setattr(dept, field, data[field])
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return json_error("Duplicate department name", 409)
    log(user.id, "update", "department", dept.id)
    return jsonify({"message": "updated", "department": dept.to_dict()})

@api_bp.delete("/departments/<int:dept_id>")
@jwt_required()
def api_delete_department(dept_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN):
        return json_error("Forbidden", 403)
    dept = db.session.get(Department, dept_id)
    if not dept:
        return json_error("Not found", 404)
    db.session.delete(dept)
    db.session.commit()
    log(user.id, "delete", "department", dept_id)
    return jsonify({"message": "deleted"})

# -------------------------
# Tasks (Admin/Staff)
# -------------------------
@api_bp.get("/tasks")
@jwt_required()
def api_list_tasks():
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Forbidden", 403)
    dept_id = request.args.get("department_id", type=int)
    q = db.session.query(Task).order_by(Task.created_at.desc())
    if dept_id:
        q = q.filter_by(department_id=dept_id)
    tasks = q.all()
    return jsonify({"items": [t.to_dict() for t in tasks]})

@api_bp.post("/tasks")
@jwt_required()
def api_create_task():
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Forbidden", 403)

    data = request.get_json(silent=True) or {}
    department_id = data.get("department_id")
    title = (data.get("title") or "").strip()
    details = (data.get("details") or "").strip() or None
    assigned_to_id = data.get("assigned_to_id")

    if not department_id or not title:
        return json_error("department_id and title are required", 400)

    dept = db.session.get(Department, int(department_id))
    if not dept:
        return json_error("Invalid department_id", 400)

    if assigned_to_id:
        assignee = db.session.get(User, int(assigned_to_id))
        if not assignee or assignee.role != ROLE_STAFF:
            return json_error("assigned_to_id must be a staff user", 400)

    task = Task(
        department_id=dept.id,
        title=title,
        details=details,
        status="open",
        created_by_id=user.id,
        assigned_to_id=int(assigned_to_id) if assigned_to_id else None
    )
    db.session.add(task)
    db.session.commit()

    log(user.id, "create", "task", task.id)
    return jsonify({"message": "created", "task": task.to_dict()}), 201

@api_bp.get("/tasks/<int:task_id>")
@jwt_required()
def api_get_task(task_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Forbidden", 403)
    task = db.session.get(Task, task_id)
    if not task:
        return json_error("Not found", 404)
    return jsonify({"task": task.to_dict()})

@api_bp.put("/tasks/<int:task_id>")
@jwt_required()
def api_update_task(task_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN, ROLE_STAFF):
        return json_error("Forbidden", 403)
    task = db.session.get(Task, task_id)
    if not task:
        return json_error("Not found", 404)

    data = request.get_json(silent=True) or {}
    for field in ["title", "details", "status", "assigned_to_id", "department_id"]:
        if field in data:
            setattr(task, field, data[field])

    db.session.commit()
    log(user.id, "update", "task", task.id)
    return jsonify({"message": "updated", "task": task.to_dict()})

@api_bp.delete("/tasks/<int:task_id>")
@jwt_required()
def api_delete_task(task_id: int):
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN):
        return json_error("Forbidden", 403)
    task = db.session.get(Task, task_id)
    if not task:
        return json_error("Not found", 404)
    db.session.delete(task)
    db.session.commit()
    log(user.id, "delete", "task", task_id)
    return jsonify({"message": "deleted"})

# -------------------------
# Audit logs (Admin only)
# -------------------------
@api_bp.get("/audit-logs")
@jwt_required()
def api_list_audit_logs():
    user = current_api_user()
    if not require_role(user, ROLE_ADMIN):
        return json_error("Forbidden", 403)
    logs = db.session.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(200).all()
    return jsonify({"items": [l.to_dict() for l in logs]})

# -------------------------
# "Inter-department communication" simulation endpoints
# -------------------------
@api_bp.get("/departments/<string:dept_name>/ping")
@jwt_required()
def api_ping_department(dept_name: str):
    """Dummy endpoint to simulate 'department APIs' used by management portals."""
    dept_name = dept_name.lower()
    valid = {"medicine", "sanitation", "orthopedics", "radiology", "pharmacy", "billing"}
    if dept_name not in valid:
        return json_error("Unknown department", 404, known=sorted(list(valid)))
    return jsonify({
        "department": dept_name,
        "status": "ok",
        "message": f"{dept_name} service reachable",
        "timestamp": __import__("datetime").datetime.utcnow().isoformat() + "Z"
    })
