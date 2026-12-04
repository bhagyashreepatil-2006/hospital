import os
from datetime import date, timedelta
from flask import Flask, flash, redirect, render_template, url_for
from flask_wtf.csrf import CSRFProtect
from config import Config
from models import db, Donor, BloodRequest, BloodUnit, User
from routes.donors import donors_bp
from routes.requests import requests_bp
from routes.inventory import inventory_bp
from routes.auth import auth_bp, staff_required
from routes.donor_account import donor_account_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    os.makedirs(os.path.join(os.path.dirname(__file__), "instance"), exist_ok=True)
    db.init_app(app)
    CSRFProtect(app)

    app.register_blueprint(donors_bp)
    app.register_blueprint(requests_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(donor_account_bp)

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/favicon.ico")
    def favicon():
        return redirect(url_for("static", filename="favicon.svg"))

    @app.post("/demo/load-sample-data")
    @staff_required
    def load_sample_data():
        """Add clearly fictional records for a repeatable classroom demo."""
        if not Donor.query.filter_by(name="Asha Demo", phone="9000000001").first():
            db.session.add(Donor(name="Asha Demo", blood_group="O+", city="Pune", phone="9000000001"))
        if not Donor.query.filter_by(name="Meera Sample", phone="9000000102").first():
            db.session.add(Donor(name="Meera Sample", blood_group="O+", city="Pune", phone="9000000102"))
        if not BloodRequest.query.filter_by(patient_name="Sample Patient", hospital="Demo City Hospital").first():
            db.session.add(BloodRequest(
                patient_name="Sample Patient", blood_group="O+", units=2,
                hospital="Demo City Hospital", city="Pune", contact="9000000202",
                urgency="Urgent", status="Open",
            ))
        today = date.today()
        has_demo_batch = BloodUnit.query.filter(
            BloodUnit.blood_group == "O+",
            BloodUnit.units == 3,
            BloodUnit.status == "Available",
            BloodUnit.expiry_date >= today,
        ).first()
        if not has_demo_batch:
            db.session.add(BloodUnit(
                blood_group="O+", units=3, collection_date=today,
                expiry_date=today + timedelta(days=5), status="Available",
            ))
        db.session.commit()
        flash("Fictional demo data is ready. Visit Requests to see donor matches.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/dashboard")
    def dashboard():
        from datetime import date, timedelta
        soon = date.today() + timedelta(days=7)
        return render_template(
            "dashboard.html",
            donor_count=Donor.query.count(),
            open_requests=BloodRequest.query.filter_by(status="Open").count(),
            available_units=sum(u.units for u in BloodUnit.query.filter_by(status="Available").all()),
            expiring=BloodUnit.query.filter(BloodUnit.status == "Available", BloodUnit.expiry_date <= soon).order_by(BloodUnit.expiry_date).all(),
        )

    with app.app_context():
        db.create_all()
        # Add account columns to existing SQLite databases without deleting donor rows.
        with db.engine.begin() as connection:
            donor_columns = {
                row[1] for row in connection.exec_driver_sql("PRAGMA table_info(donor)").fetchall()
            }
            if "email" not in donor_columns:
                connection.exec_driver_sql("ALTER TABLE donor ADD COLUMN email VARCHAR(254)")
            if "password_hash" not in donor_columns:
                connection.exec_driver_sql("ALTER TABLE donor ADD COLUMN password_hash VARCHAR(255)")
            if "latitude" not in donor_columns:
                connection.exec_driver_sql("ALTER TABLE donor ADD COLUMN latitude FLOAT")
            if "longitude" not in donor_columns:
                connection.exec_driver_sql("ALTER TABLE donor ADD COLUMN longitude FLOAT")
            if "route_consent" not in donor_columns:
                connection.exec_driver_sql(
                    "ALTER TABLE donor ADD COLUMN route_consent BOOLEAN NOT NULL DEFAULT 0"
                )
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_donor_email ON donor (email)"
            )

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
