"""Display helpers for countries: which flag image exists, where the capital is, and the wide region
used to group destinations on the homepage. Presentation only; the catalogue itself lives in the database."""
from pathlib import Path

FLAG_DIR = Path(__file__).resolve().parent.parent / "static" / "images" / "flags"
# Only flags that could be drawn faithfully are included. Other countries show their ISO code instead.
FLAGS = frozenset(path.stem for path in FLAG_DIR.glob("*.svg"))

# Capital or main city (latitude, longitude), rounded: positions the pins on the homepage globe.
CAPITALS = {
    "AE": (24.5, 54.4), "AR": (-34.6, -58.4), "AT": (48.2, 16.4), "AU": (-35.3, 149.1), "BE": (50.8, 4.4),
    "BR": (-15.8, -47.9), "CA": (45.4, -75.7), "CH": (46.9, 7.4), "CL": (-33.4, -70.7), "CN": (39.9, 116.4),
    "CO": (4.7, -74.1), "CZ": (50.1, 14.4), "DE": (52.5, 13.4), "DK": (55.7, 12.6), "EE": (59.4, 24.8),
    "EG": (30.0, 31.2), "ES": (40.4, -3.7), "FI": (60.2, 24.9), "FR": (48.9, 2.4), "GB": (51.5, -0.1),
    "GH": (5.6, -0.2), "HK": (22.3, 114.2), "HU": (47.5, 19.0), "IE": (53.3, -6.3), "IL": (32.1, 34.8),
    "IN": (28.6, 77.2), "IT": (41.9, 12.5), "JP": (35.7, 139.7), "KE": (-1.3, 36.8), "KR": (37.6, 127.0),
    "MA": (34.0, -6.8), "MX": (19.4, -99.1), "MY": (3.1, 101.7), "NG": (9.1, 7.5), "NL": (52.4, 4.9),
    "NO": (59.9, 10.8), "NZ": (-41.3, 174.8), "PL": (52.2, 21.0), "PT": (38.7, -9.1), "QA": (25.3, 51.5),
    "RW": (-1.9, 30.1), "SA": (24.7, 46.7), "SE": (59.3, 18.1), "SG": (1.4, 103.8), "TH": (13.8, 100.5),
    "TR": (39.9, 32.9), "US": (38.9, -77.0), "ZA": (-25.7, 28.2),
}

# Wide region -> the catalogue's own region names.
REGION_GROUPS = (
    ("europe", "Europe", ("Western Europe", "Northern Europe", "Southern Europe", "Central Europe",
                          "Eastern Europe", "Europe", "Europe and Middle East")),
    ("americas", "Americas", ("North America", "Latin America", "South America", "Central America", "Caribbean")),
    ("asia-pacific", "Asia and Pacific", ("East Asia", "South Asia", "Southeast Asia", "Central Asia", "Asia",
                                          "Oceania")),
    ("middle-east-africa", "Middle East and Africa", ("Middle East", "Africa", "North Africa", "Sub-Saharan Africa")),
)
_GROUP_OF = {name: key for key, _label, names in REGION_GROUPS for name in names}


def flag_file(iso_code):
    """Static path of a country's flag, or None when there is no drawing for it."""
    code = (iso_code or "").lower()
    return f"images/flags/{code}.svg" if code in FLAGS else None


def capital(iso_code):
    return CAPITALS.get((iso_code or "").upper())


def region_group(region):
    return _GROUP_OF.get(region or "")


def group_destinations(countries, limit=11):
    """Countries for the homepage explorer, in the order given (featured first).

    Returns (tabs, cards): tabs are (key, label, number listed) for regions that have countries, and cards are
    (country, keys) with the tab keys each card belongs to. The "featured" tab shows the first `limit`.
    """
    featured = {c.id for c in countries[:limit]}
    totals, cards = {}, []
    for country in countries:
        key = region_group(country.region)
        keys = ["featured"] if country.id in featured else []
        if key:
            totals[key] = totals.get(key, 0) + 1
            keys.append(key)
        if keys:
            cards.append((country, keys))
    tabs = [("featured", "Featured", len(featured))] if featured else []
    tabs += [(key, label, totals[key]) for key, label, _names in REGION_GROUPS if totals.get(key)]
    return tabs, cards


def globe_stops(countries, limit=8):
    """(country, latitude, longitude) for the homepage globe: one country from each wide region in turn,
    so the route crosses the world. Only countries with a known capital position and a flag."""
    queues = {}
    for country in countries:
        key = region_group(country.region)
        if key and capital(country.iso_code) and flag_file(country.iso_code):
            queues.setdefault(key, []).append(country)
    stops = []
    while len(stops) < limit and any(queues.values()):
        for key, _label, _names in REGION_GROUPS:
            if queues.get(key) and len(stops) < limit:
                country = queues[key].pop(0)
                stops.append((country, *capital(country.iso_code)))
    return stops
