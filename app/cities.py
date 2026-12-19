"""Cities Dhoop watches.

The list is the winter fog-and-cold belt of north and central India, where
morning visibility and wind chill actually change how a working day goes.
Coordinates are city centres; Open-Meteo snaps them to its nearest grid cell.
"""

CITIES = [
    {"slug": "delhi", "name": "Delhi", "state": "Delhi", "lat": 28.6139, "lon": 77.2090},
    {"slug": "gurugram", "name": "Gurugram", "state": "Haryana", "lat": 28.4595, "lon": 77.0266},
    {"slug": "noida", "name": "Noida", "state": "Uttar Pradesh", "lat": 28.5355, "lon": 77.3910},
    {"slug": "jaipur", "name": "Jaipur", "state": "Rajasthan", "lat": 26.9124, "lon": 75.7873},
    {"slug": "chandigarh", "name": "Chandigarh", "state": "Punjab and Haryana", "lat": 30.7333, "lon": 76.7794},
    {"slug": "lucknow", "name": "Lucknow", "state": "Uttar Pradesh", "lat": 26.8467, "lon": 80.9462},
    {"slug": "kanpur", "name": "Kanpur", "state": "Uttar Pradesh", "lat": 26.4499, "lon": 80.3319},
    {"slug": "varanasi", "name": "Varanasi", "state": "Uttar Pradesh", "lat": 25.3176, "lon": 82.9739},
    {"slug": "patna", "name": "Patna", "state": "Bihar", "lat": 25.5941, "lon": 85.1376},
    {"slug": "bhopal", "name": "Bhopal", "state": "Madhya Pradesh", "lat": 23.2599, "lon": 77.4126},
]

BY_SLUG = {c["slug"]: c for c in CITIES}


def get(slug: str):
    return BY_SLUG.get(slug)
