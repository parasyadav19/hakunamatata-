import math

from app.config import ALLOWED_RADIUS_METERS, COLLEGE_LAT, COLLEGE_LON


def calculate_distance(lat1, lon1, lat2, lon2):
    """Haversine distance in meters."""
    R = 6371000
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def is_inside_geofence(lat, lon):
    d = calculate_distance(lat, lon, COLLEGE_LAT, COLLEGE_LON)
    return d <= ALLOWED_RADIUS_METERS, d