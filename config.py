import os
import secrets

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    ADMIN_PASSWORD = os.environ.get("LIFELINK_ADMIN_PASSWORD")
    GOOGLE_ROUTES_API_KEY = os.environ.get("GOOGLE_ROUTES_API_KEY")
    GOOGLE_GEOCODING_API_KEY = os.environ.get("GOOGLE_GEOCODING_API_KEY")
    MAX_TRAFFIC_DELAY_PERCENT = 25
    MAX_DONOR_ROUTES_PER_SEARCH = 25
    CITY_SEARCH_RADIUS_KM = 30
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(BASE_DIR, "instance", "blood_donor.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
