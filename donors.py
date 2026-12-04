import re
import json
import urllib.error
import urllib.parse
import urllib.request
from functools import lru_cache

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy import func
from sqlalchemy import func, or_
from models import db, Donor
from routes.auth import staff_required
from werkzeug.security import generate_password_hash

donors_bp = Blueprint("donors", __name__, url_prefix="/donors")
BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
_CITY_ALIASES = {
    "vijayapur": ("vijayapur", "vijayapura", "bijapur"),
    "vijayapura": ("vijayapur", "vijayapura", "bijapur"),
    "bijapur": ("vijayapur", "vijayapura", "bijapur"),
    "belagavi": ("belagavi", "belgaum"),
    "belgaum": ("belagavi", "belgaum"),
}
# Approximate city centres used for local searches; map pins still use the
# donor's GPS coordinates. Search radius is configurable.
_CITY_CENTRES = {
    "vijayapur": (16.8302, 75.7100),
    "vijayapura": (16.8302, 75.7100),
    "bijapur": (16.8302, 75.7100),
    "belagavi": (15.8497, 74.4977),
    "belgaum": (15.8497, 74.4977),
}


def _city_key(city):
    return (city or "").strip().split(",", 1)[0].strip().lower()


def _filter_exact_city(query, city):
    """Match the saved city name exactly, ignoring letter case and outer spaces."""
    city = (city or "").strip()
    if city:
        query = query.filter(func.lower(func.trim(Donor.city)) == city.lower())
    """Match exact city or known local aliases, ignoring case and whitespace."""
    key = _city_key(city)
    if key:
        saved_city = func.lower(func.trim(Donor.city))
        names = _CITY_ALIASES.get(key, (key,))
        query = query.filter(or_(saved_city.in_(names), saved_city.like(f"{key},%")))
    return query


def _distance_km(point_a, point_b):
    from math import asin, cos, radians, sin, sqrt
    lat1, lon1 = map(radians, point_a)
    lat2, lon2 = map(radians, point_b)
    delta_lat, delta_lon = lat2 - lat1, lon2 - lon1
    value = sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    return 6371 * 2 * asin(sqrt(value))


@lru_cache(maxsize=256)
def _geocode_city_cached(city, api_key):
    """Look up an Indian city once per app process and cache the result."""
    if not api_key:
        return None, "Set GOOGLE_GEOCODING_API_KEY to center the map on this city. Matching donor pins can still appear without city geocoding."
    params = urllib.parse.urlencode({
        "address": f"{city}, India",
        "components": "country:IN",
        "key": api_key,
    })
    url = f"https://maps.googleapis.com/maps/api/geocode/json?{params}"
    api_request = urllib.request.Request(url, headers={"User-Agent": "LifeLinkStudentProject/1.0"})
    try:
        with urllib.request.urlopen(api_request, timeout=8) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None, "The city lookup service could not be reached. Check your internet connection."
    status = data.get("status")
    if status == "ZERO_RESULTS":
        return None, "Could not find that city in India. Check the spelling and try again."
    if status != "OK" or not data.get("results"):
        return None, f"Google Geocoding returned {status or 'an unknown error'}. Check the API key and Geocoding API setup."
    location = data["results"][0].get("geometry", {}).get("location", {})
    try:
        latitude, longitude = float(location["lat"]), float(location["lng"])
    except (KeyError, TypeError, ValueError):
        return None, "The city lookup returned no usable map coordinates."
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None, "The city lookup returned invalid coordinates."
    return (latitude, longitude), None


def _city_search_center(city):
    """Use known local centers, or geocode any other entered Indian city."""
    key = _city_key(city)
    known_center = _CITY_CENTRES.get(key)
    if known_center:
        return known_center, None
    api_key = current_app.config.get("GOOGLE_GEOCODING_API_KEY")
    return _geocode_city_cached(key, api_key)


def _keep_donors_near_city_center(donors, center):
    if not center:
        return donors
    radius = current_app.config.get("CITY_SEARCH_RADIUS_KM", 30)
    return [
        donor for donor in donors
        if donor.latitude is not None and donor.longitude is not None
        and _distance_km(center, (donor.latitude, donor.longitude)) <= radius
    ]


@donors_bp.route("/")
@staff_required
def list_donors():
    group = request.args.get("blood_group", "")
    city = request.args.get("city", "").strip()
    page = request.args.get("page", 1, type=int)
    query = Donor.query.filter_by(available=True)
    if group in BLOOD_GROUPS:
        query = query.filter_by(blood_group=group)
    query = _filter_exact_city(query, city)
    pagination = query.order_by(Donor.name).paginate(page=page, per_page=10, error_out=False)
    return render_template(
        "donors.html",
        donors=pagination.items,
        pagination=pagination,
        groups=BLOOD_GROUPS,
        selected_group=group,
        city=city,
    )


@donors_bp.route("/map")
@staff_required
def donor_map():
    """Show only available donors who explicitly shared map coordinates."""
    """Show matching donor records and map only their valid shared locations."""
    group = request.args.get("blood_group", "").strip()
    city = request.args.get("city", "").strip()
    query = Donor.query.filter(
        Donor.available.is_(True),
        Donor.latitude.isnot(None),
        Donor.longitude.isnot(None),
    )
    query = Donor.query.filter(Donor.available.is_(True))
    if group in BLOOD_GROUPS:
        query = query.filter_by(blood_group=group)
    else:
        group = ""
    query = _filter_exact_city(query, city)

    donors = query.order_by(Donor.name).all()
    matching_donors = query.order_by(Donor.name).all()
    located_donors = [
        donor for donor in matching_donors
        if donor.latitude is not None and donor.longitude is not None
    ]
    map_center = None
    geocode_error = None
    if city:
        map_center, geocode_error = _city_search_center(city)
    if city and map_center is None:
        donors = []
        outside_search_area_count = 0
    else:
        donors = _keep_donors_near_city_center(located_donors, map_center)
        outside_search_area_count = len(located_donors) - len(donors)
    map_donors = [
        {
            "name": donor.name,
            "blood_group": donor.blood_group,
            "city": donor.city,
            "latitude": donor.latitude,
            "longitude": donor.longitude,
            "route_consent": donor.route_consent,
        }
        for donor in donors
    ]
    return render_template(
        "donor_map.html",
        donors=map_donors,
        donor_match_count=len(matching_donors),
        donor_location_count=len(located_donors),
        donors_outside_area_count=outside_search_area_count,
        groups=BLOOD_GROUPS,
        selected_group=group,
        city=city,
        max_delay_percent=current_app.config.get("MAX_TRAFFIC_DELAY_PERCENT", 25),
        max_route_donors=current_app.config.get("MAX_DONOR_ROUTES_PER_SEARCH", 25),
        map_center=map_center,
        geocode_error=geocode_error,
    )


def _seconds(duration):
    """Parse a Routes API duration such as '123.4s'."""
    if not isinstance(duration, str) or not duration.endswith("s"):
        return None
    try:
        return float(duration[:-1])
    except ValueError:
        return None


def _get_traffic_aware_routes(origin, donor):
    """Ask Google Routes for traffic-aware route alternatives to one donor."""
    key = current_app.config.get("GOOGLE_ROUTES_API_KEY")
    body = {
        "origin": {"location": {"latLng": {"latitude": origin[0], "longitude": origin[1]}}},
        "destination": {"location": {"latLng": {"latitude": donor.latitude, "longitude": donor.longitude}}},
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE",
        "computeAlternativeRoutes": True,
        "requestedReferenceRoutes": ["SHORTER_DISTANCE"],
    }
    api_request = urllib.request.Request(
        "https://routes.googleapis.com/directions/v2:computeRoutes",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": key,
            "X-Goog-FieldMask": "routes.distanceMeters,routes.duration,routes.staticDuration,routes.polyline.encodedPolyline,routes.routeLabels",
        },
        method="POST",
    )
    with urllib.request.urlopen(api_request, timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))

    route_options = []
    for route in data.get("routes", []):
        duration_seconds = _seconds(route.get("duration"))
        static_seconds = _seconds(route.get("staticDuration"))
        distance_meters = route.get("distanceMeters")
        if duration_seconds is None or static_seconds is None or not isinstance(distance_meters, (int, float)):
            continue
        delay_percent = max(0, round(((duration_seconds - static_seconds) / max(static_seconds, 1)) * 100))
        route_options.append({
            "distance_meters": int(distance_meters),
            "duration_seconds": round(duration_seconds),
            "traffic_delay_percent": delay_percent,
            "polyline": route.get("polyline", {}).get("encodedPolyline", ""),
            "labels": route.get("routeLabels", []),
        })
    return route_options


@donors_bp.post("/route-options")
@staff_required
def route_options():
    """Return the shortest route per donor after excluding high-delay routes."""
    if not current_app.config.get("GOOGLE_ROUTES_API_KEY"):
        return jsonify(error="Traffic-aware routes are not configured. Ask your teacher or guardian to set the API key."), 503

    payload = request.get_json(silent=True) or {}
    try:
        origin = (float(payload.get("latitude")), float(payload.get("longitude")))
    except (TypeError, ValueError):
        return jsonify(error="Allow location access so the app can calculate road routes from your current position."), 400
    if not (-90 <= origin[0] <= 90 and -180 <= origin[1] <= 180):
        return jsonify(error="The starting location is invalid."), 400

    group = payload.get("blood_group", "")
    city = str(payload.get("city", "")).strip()[:80]
    query = Donor.query.filter(
        Donor.available.is_(True),
        Donor.latitude.isnot(None),
        Donor.longitude.isnot(None),
        Donor.route_consent.is_(True),
    )
    if group in BLOOD_GROUPS:
        query = query.filter_by(blood_group=group)
    query = _filter_exact_city(query, city)
    donors = query.order_by(Donor.name).all()
    donors_before_area_filter = len(donors)
    if city:
        map_center, geocode_error = _city_search_center(city)
        if map_center is None:
            return jsonify(error=geocode_error or "Could not locate the searched city."), 400
        donors = _keep_donors_near_city_center(donors, map_center)
    if not donors:
        if city and donors_before_area_filter:
            return jsonify(routes=[], message="Matching donors have saved GPS pins outside the searched city area. Ask them to update their shared location from My donor profile.")
        return jsonify(routes=[], message="No matching available donors have both shared a location and agreed to routing estimates.")
    max_donors = current_app.config.get("MAX_DONOR_ROUTES_PER_SEARCH", 25)
    if len(donors) > max_donors:
        return jsonify(error=f"This search matches {len(donors)} donors. Narrow the city or blood-group filters to {max_donors} or fewer before requesting route estimates."), 400

    max_delay = current_app.config.get("MAX_TRAFFIC_DELAY_PERCENT", 25)
    valid_routes = []
    excluded_routes = 0
    try:
        for donor in donors:
            options = _get_traffic_aware_routes(origin, donor)
            for option in options:
                if option["traffic_delay_percent"] <= max_delay:
                    valid_routes.append({
                        "donor_id": donor.id,
                        "name": donor.name,
                        "blood_group": donor.blood_group,
                        "city": donor.city,
                        "latitude": donor.latitude,
                        "longitude": donor.longitude,
                        **option,
                    })
                else:
                    excluded_routes += 1
    except urllib.error.HTTPError as error:
        # Do not expose the API key or raw provider response in the page.
        current_app.logger.warning("Routes API returned HTTP %s", error.code)
        return jsonify(error="The routing service rejected the request. Check the Routes API setup with your teacher or guardian."), 502
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return jsonify(error="Could not reach the routing service. Check your internet connection and try again."), 502

    valid_routes.sort(key=lambda item: (item["distance_meters"], item["duration_seconds"]))
    if not valid_routes:
        return jsonify(
            routes=[],
            excluded_routes=excluded_routes,
            message=f"No route passed the current congestion limit ({max_delay}% delay). Try another area or check routes again later.",
        )
    return jsonify(routes=valid_routes, excluded_routes=excluded_routes, max_delay_percent=max_delay)


@donors_bp.route("/new", methods=["GET", "POST"])
def new_donor():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        group = request.form.get("blood_group", "")
        city = request.form.get("city", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        latitude_text = request.form.get("latitude", "").strip()
        longitude_text = request.form.get("longitude", "").strip()
        route_consent = request.form.get("route_consent") == "on"
        latitude = longitude = None
        location_error = None
        if latitude_text or longitude_text:
            if not latitude_text or not longitude_text:
                location_error = "Please share both location coordinates, or leave location blank."
            else:
                try:
                    latitude = float(latitude_text)
                    longitude = float(longitude_text)
                    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                        location_error = "The shared location is outside valid coordinate ranges."
                except ValueError:
                    location_error = "The shared location is invalid. Please share it again."
        if not all([name, city, phone, email, password]) or group not in BLOOD_GROUPS:
            flash("Please complete all fields and choose a valid blood group.", "error")
        elif location_error:
            flash(location_error, "error")
        elif len(name) > 100 or len(city) > 80 or len(phone) > 30 or len(email) > 254:
            flash("One or more fields are longer than allowed.", "error")
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Enter a valid email address.", "error")
        elif len(password) < 8 or len(password) > 128:
            flash("Choose a password between 8 and 128 characters.", "error")
        elif Donor.query.filter_by(email=email).first():
            flash("An account already uses that email. Sign in to edit your profile.", "error")
        else:
            donor = Donor(
                name=name, email=email, password_hash=generate_password_hash(password),
                blood_group=group, city=city, phone=phone,
                latitude=latitude, longitude=longitude,
                route_consent=route_consent and latitude is not None and longitude is not None,
            )
            db.session.add(donor)
            db.session.commit()
            session.clear()
            session["donor_id"] = donor.id
            flash("Donor registration complete. You can review or edit your details below.", "success")
            return redirect(url_for("donor_account.profile"))
    return render_template("donor_form.html", groups=BLOOD_GROUPS)