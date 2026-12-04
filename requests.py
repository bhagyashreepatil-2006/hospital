from flask import Blueprint, flash, redirect, render_template, request, url_for
from models import db, BloodRequest, Donor
from routes.donors import BLOOD_GROUPS
from routes.auth import staff_required

requests_bp = Blueprint("requests", __name__, url_prefix="/requests")


@requests_bp.route("/")
@staff_required
def list_requests():
    requests = BloodRequest.query.order_by(BloodRequest.created_at.desc(), BloodRequest.id.desc()).all()
    donor_matches = {}
    for item in requests:
        donor_matches[item.id] = Donor.query.filter(
            Donor.available.is_(True),
            Donor.blood_group == item.blood_group,
            Donor.city.ilike(item.city.strip()),
        ).order_by(Donor.name).limit(3).all()
    return render_template("requests.html", requests=requests, donor_matches=donor_matches, groups=BLOOD_GROUPS)


@requests_bp.route("/new", methods=["GET", "POST"])
def new_request():
    if request.method == "POST":
        try:
            units = int(request.form.get("units", "0"))
        except ValueError:
            units = 0
        group = request.form.get("blood_group", "")
        values = {key: request.form.get(key, "").strip() for key in ["patient_name", "hospital", "city", "contact"]}
        if group not in BLOOD_GROUPS or units < 1 or units > 20 or not all(values.values()):
            flash("Enter valid details and a request between 1 and 20 units.", "error")
        else:
            item = BloodRequest(**values, blood_group=group, units=units, urgency=request.form.get("urgency", "Urgent"))
            db.session.add(item)
            db.session.commit()
            flash("Emergency request submitted.", "success")
            return redirect(url_for("dashboard"))
    return render_template("request_form.html", groups=BLOOD_GROUPS)


@requests_bp.post("/<int:request_id>/status")
@staff_required
def update_status(request_id):
    item = db.get_or_404(BloodRequest, request_id)
    status = request.form.get("status")
    if status in ["Open", "Matched", "Fulfilled", "Cancelled"]:
        item.status = status
        db.session.commit()
        flash("Request status updated.", "success")
    return redirect(url_for("requests.list_requests"))
