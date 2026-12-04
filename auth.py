from functools import wraps
import hmac

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for

auth_bp = Blueprint("auth", __name__, url_prefix="/staff")


def staff_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("staff_authenticated"):
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("staff_authenticated"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        configured_password = current_app.config.get("ADMIN_PASSWORD")
        submitted_password = request.form.get("password", "")
        if not configured_password:
            flash("Staff access is not configured. Set LIFELINK_ADMIN_PASSWORD in PowerShell, then restart the app.", "error")
        elif hmac.compare_digest(submitted_password, configured_password):
            session.clear()
            session["staff_authenticated"] = True
            flash("Staff login successful.", "success")
            destination = request.args.get("next", "")
            if destination.startswith("/") and not destination.startswith("//"):
                return redirect(destination)
            return redirect(url_for("dashboard"))
        else:
            flash("Password did not match. Try again.", "error")

    return render_template("staff_login.html")


@auth_bp.post("/logout")
@staff_required
def logout():
    session.clear()
    flash("You have signed out of staff access.", "success")
    return redirect(url_for("index"))
