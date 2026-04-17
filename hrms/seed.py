from __future__ import annotations
from datetime import datetime, timedelta
import click

from .extensions import db
from .models import User, Bed, Department, Appointment, ROLE_ADMIN, ROLE_DOCTOR, ROLE_PATIENT, ROLE_STAFF

def seed_cli(app):
    @app.cli.command("seed")
    def seed():
        """Seed demo data (safe to run multiple times)."""
        # Users
        def upsert_user(email, full_name, role, password, specialty=None, department=None):
            u = db.session.query(User).filter_by(email=email).first()
            if not u:
                u = User(email=email, full_name=full_name, role=role, specialty=specialty, department=department, is_active=True)
                u.set_password(password)
                db.session.add(u)
                db.session.commit()
            return u

        admin = upsert_user("admin@hrms.local", "Admin User", ROLE_ADMIN, "Admin@123")
        doc1 = upsert_user("doc1@hrms.local", "Dr. Ananya Sen", ROLE_DOCTOR, "Doctor@123", specialty="Orthopedics")
        doc2 = upsert_user("doc2@hrms.local", "Dr. Ravi Kumar", ROLE_DOCTOR, "Doctor@123", specialty="Medicine")
        staff1 = upsert_user("staff1@hrms.local", "Staff Member 1", ROLE_STAFF, "Staff@123", department="Sanitation")
        patient1 = upsert_user("patient1@hrms.local", "Patient One", ROLE_PATIENT, "Patient@123")
        patient2 = upsert_user("patient2@hrms.local", "Patient Two", ROLE_PATIENT, "Patient@123")

        # Departments
        def upsert_dept(name, desc):
            d = db.session.query(Department).filter_by(name=name).first()
            if not d:
                d = Department(name=name, description=desc)
                db.session.add(d)
                db.session.commit()
            return d

        upsert_dept("Medicine", "General medicine & OPD management.")
        upsert_dept("Sanitation", "Hygiene, cleaning schedules, infection control.")
        upsert_dept("Orthopedics", "Bones/joints treatments, OT scheduling.")
        upsert_dept("Radiology", "Diagnostics (X-Ray/CT/MRI), report lifecycle.")
        upsert_dept("Pharmacy", "Drug inventory, dispensing workflow.")

        # Beds
        existing = db.session.query(Bed).count()
        if existing < 12:
            wards = ["General", "ICU", "Ortho", "Pediatrics"]
            for ward in wards:
                for i in range(1, 4):
                    bn = f"{i:02d}"
                    if not db.session.query(Bed).filter_by(ward=ward, bed_number=bn).first():
                        db.session.add(Bed(ward=ward, bed_number=bn, status="available"))
            db.session.commit()

        # Appointments
        if db.session.query(Appointment).count() < 3:
            now = datetime.now()
            db.session.add(Appointment(patient_id=patient1.id, doctor_id=doc1.id, scheduled_for=now + timedelta(days=1), status="scheduled"))
            db.session.add(Appointment(patient_id=patient2.id, doctor_id=doc2.id, scheduled_for=now + timedelta(days=2), status="scheduled"))
            db.session.commit()

        click.echo("Seed completed. Demo accounts created.")
