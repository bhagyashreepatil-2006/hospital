from functools import wraps
import hmac

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from models import db, Donor
from routes.donors import BLOOD_GROUPS

donor_account_bp = Blueprint("donor_account", __name__, url_prefix="/donor")


def donor_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("donor_id"):
            return redirect(url_for("donor_account.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@donor_account_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("donor_id"):
        return redirect(url_for("donor_account.profile"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        donor = Donor.query.filter_by(email=email).first()
        if donor and donor.password_hash and check_password_hash(donor.password_hash, password):
            session.clear()
            session["donor_id"] = donor.id
            flash("Signed in. This is your donor profile.", "success")
            destination = request.args.get("next", "")
            if destination.startswith("/") and not destination.startswith("//"):
                return redirect(destination)
            return redirect(url_for("donor_account.profile"))
        flash("Email or password did not match.", "error")

    return render_template("donor_login.html")


@donor_account_bp.route("/profile", methods=["GET", "POST"])
@donor_required
def profile():
    donor = db.session.get(Donor, session["donor_id"])
    if donor is None:
        session.clear()
        flash("Please sign in again to access your profile.", "error")
        return redirect(url_for("donor_account.login"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        group = request.form.get("blood_group", "")
        city = request.form.get("city", "").strip()
        phone = request.form.get("phone", "").strip()
        latitude_text = request.form.get("latitude", "").strip()
        longitude_text = request.form.get("longitude", "").strip()
        clear_location = request.form.get("clear_location") == "yes"
        route_consent = request.form.get("route_consent") == "on"
        if not all([name, city, phone]) or group not in BLOOD_GROUPS:
            flash("Complete each field and choose a valid blood group.", "error")
        elif len(name) > 100 or len(city) > 80 or len(phone) > 30:
            flash("One or more fields are longer than allowed.", "error")
        else:
            latitude, longitude = donor.latitude, donor.longitude
            location_error = None
            if clear_location:
                latitude = longitude = None
            elif latitude_text or longitude_text:
                if not latitude_text or not longitude_text:
                    location_error = "Please share both location coordinates, or remove the saved location."
                else:
                    try:
                        latitude = float(latitude_text)
                        longitude = float(longitude_text)
                        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                            location_error = "The shared location is outside valid coordinate ranges."
                    except ValueError:
                        location_error = "The shared location is invalid. Please share it again."

            if location_error:
                flash(location_error, "error")
            else:
                donor.name = name
                donor.blood_group = group
                donor.city = city
                donor.phone = phone
                donor.available = request.form.get("available") == "on"
                donor.latitude = latitude
                donor.longitude = longitude
                donor.route_consent = route_consent and latitude is not None and longitude is not None
                db.session.commit()
                flash("Your donor details have been updated.", "success")
                return redirect(url_for("donor_account.profile"))

    return render_template("donor_profile.html", donor=donor, groups=BLOOD_GROUPS)


@donor_account_bp.post("/logout")
@donor_required
def logout():
    session.clear()
    flash("You have signed out of your donor account.", "success")
    return redirect(url_for("index"))
