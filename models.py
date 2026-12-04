from datetime import date
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Donor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(254), nullable=True)
    password_hash = db.Column(db.String(255), nullable=True)
    blood_group = db.Column(db.String(3), nullable=False, index=True)
    city = db.Column(db.String(80), nullable=False, index=True)
    phone = db.Column(db.String(30), nullable=False)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    route_consent = db.Column(db.Boolean, default=False, nullable=False)
    available = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.Date, default=date.today, nullable=False)


class BloodRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_name = db.Column(db.String(100), nullable=False)
    blood_group = db.Column(db.String(3), nullable=False, index=True)
    units = db.Column(db.Integer, nullable=False)
    hospital = db.Column(db.String(150), nullable=False)
    city = db.Column(db.String(80), nullable=False, index=True)
    contact = db.Column(db.String(30), nullable=False)
    urgency = db.Column(db.String(20), default="Urgent", nullable=False)
    status = db.Column(db.String(20), default="Open", nullable=False, index=True)
    created_at = db.Column(db.Date, default=date.today, nullable=False)


class BloodUnit(db.Model):
    """Inventory is stored in batches so expiry can be tracked accurately."""
    id = db.Column(db.Integer, primary_key=True)
    blood_group = db.Column(db.String(3), nullable=False, index=True)
    units = db.Column(db.Integer, nullable=False)
    collection_date = db.Column(db.Date, nullable=False)
    expiry_date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(20), default="Available", nullable=False, index=True)


class User(db.Model):
    """Basic staff account record; authentication is a later extension."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    role = db.Column(db.String(20), default="staff", nullable=False)
