from datetime import date
from flask import Blueprint, flash, redirect, render_template, request, url_for
from models import db, BloodUnit
from routes.donors import BLOOD_GROUPS
from routes.auth import staff_required

inventory_bp = Blueprint("inventory", __name__, url_prefix="/inventory")


@inventory_bp.route("/", methods=["GET", "POST"])
@staff_required
def inventory():
    if request.method == "POST":
        group = request.form.get("blood_group", "")
        try:
            units = int(request.form.get("units", "0"))
            collected = date.fromisoformat(request.form.get("collection_date", ""))
            expiry = date.fromisoformat(request.form.get("expiry_date", ""))
        except ValueError:
            units, collected, expiry = 0, None, None
        if group not in BLOOD_GROUPS or units < 1 or units > 500 or not collected or not expiry or expiry <= collected:
            flash("Enter a valid blood group, unit count, and expiry date after collection.", "error")
        else:
            db.session.add(BloodUnit(blood_group=group, units=units, collection_date=collected, expiry_date=expiry))
            db.session.commit()
            flash("Inventory batch added.", "success")
            return redirect(url_for("inventory.inventory"))
    batches = BloodUnit.query.order_by(BloodUnit.expiry_date).all()
    today = date.today()
    active = [b for b in batches if b.status == "Available" and b.expiry_date >= today]
    totals = {group: sum(b.units for b in active if b.blood_group == group) for group in BLOOD_GROUPS}
    return render_template("inventory.html", batches=batches, groups=BLOOD_GROUPS, totals=totals, today=today)


@inventory_bp.post("/<int:batch_id>/discard")
@staff_required
def discard_batch(batch_id):
    batch = db.get_or_404(BloodUnit, batch_id)
    batch.status = "Discarded"
    db.session.commit()
    flash("Batch marked as discarded.", "success")
    return redirect(url_for("inventory.inventory"))
