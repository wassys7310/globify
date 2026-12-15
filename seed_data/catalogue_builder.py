"""Building blocks for the extended demo catalogue.

Universities in the ``universities_*`` modules are written compactly with ``uni(...)`` and list
the subjects they are known to teach as an "offerings" string, e.g. ``"M:CS,DS,ME|B:CS|P:PHY"``
(M = master's, B = bachelor's, P = PhD). Programs are then built from those offerings.

HONESTY RULES FOR GENERATED PROGRAMS
------------------------------------
* The university, its city, country and website are real and well established.
* The program TITLE follows the country's usual naming convention (e.g. "MSc Computer Science",
  "MS in Computer Science"). The official title at the university may differ.
* DURATION, INTAKE and LANGUAGE are the country's typical values for that degree level, not values
  checked for the individual program. They exist so the Finder has realistic variation.
* Tuition, entry requirements and deadlines are NOT recorded (left empty or "Not verified").
* Every record is saved with is_demo=True and no verification date, so the site labels it
  "Demo data" until an administrator checks it against the official page.
"""

ALL = "Bachelor, Master, PhD"
GRAD = "Master, PhD"

# field key -> (field name shown in the catalogue, is it an arts/social-science subject?)
FIELDS = {
    "CS": ("Computer Science", False), "AI": ("Artificial Intelligence", False), "DS": ("Data Science", False),
    "CY": ("Cybersecurity", False), "SE": ("Software Engineering", False), "CE": ("Computer Engineering", False),
    "EE": ("Electrical Engineering", False), "EL": ("Electronics Engineering", False),
    "ME": ("Mechanical Engineering", False), "CIV": ("Civil Engineering", False), "CHE": ("Chemical Engineering", False),
    "BME": ("Biomedical Engineering", False), "AE": ("Aerospace Engineering", False),
    "AUTO": ("Automotive Engineering", False), "ENV": ("Environmental Engineering", False),
    "BUS": ("Business Administration", True), "MBA": ("Business Administration", True), "FIN": ("Finance", False),
    "ACC": ("Accounting", False), "MKT": ("Marketing", False), "BA": ("Business Analytics", False),
    "ECO": ("Economics", False), "MGT": ("Management", False), "MATH": ("Mathematics", False),
    "PHY": ("Physics", False), "CHEM": ("Chemistry", False), "BIO": ("Biotechnology", False),
    "ARCH": ("Architecture", True), "DES": ("Design", True), "PH": ("Public Health", False),
    "PSY": ("Psychology", False), "EDU": ("Education", True), "LAW": ("Law", True),
    "MED": ("Media and Communication", True), "HOS": ("Hospitality and Tourism", False),
    "AGR": ("Agriculture and Food Science", False), "IR": ("International Relations", True),
    "ES": ("Environmental Science", False), "STAT": ("Statistics", False), "ROB": ("Robotics", False),
}

MONTHS_BY_LEVEL = {"M": "Master", "B": "Bachelor", "P": "PhD"}

# Typical (NOT program-verified) conventions per country:
# (master months, bachelor months, phd months, master intake, bachelor intake,
#  master language, bachelor language, title style)
_EU_EN = "English"
CONVENTIONS = {
    "united-kingdom": (12, 36, 36, "September", "September", "English", "English", "uk"),
    "ireland": (12, 48, 48, "September", "September", "English", "English", "uk"),
    "germany": (24, 36, 36, "October", "October", _EU_EN, "German", "intl"),
    "austria": (24, 36, 36, "October", "October", _EU_EN, "German", "intl"),
    "switzerland": (24, 36, 48, "September", "September", _EU_EN, "German", "intl"),
    "france": (24, 36, 36, "September", "September", _EU_EN, "French", "intl"),
    "italy": (24, 36, 36, "September", "September", _EU_EN, "Italian", "intl"),
    "spain": (12, 48, 36, "September", "September", _EU_EN, "Spanish", "intl"),
    "portugal": (24, 36, 48, "September", "September", _EU_EN, "Portuguese", "intl"),
    "netherlands": (12, 36, 48, "September", "September", _EU_EN, "English", "intl"),
    "belgium": (12, 36, 48, "September", "September", _EU_EN, "Dutch", "intl"),
    "denmark": (24, 36, 36, "September", "September", _EU_EN, "Danish", "intl"),
    "sweden": (24, 36, 48, "August", "August", _EU_EN, "Swedish", "intl"),
    "norway": (24, 36, 36, "August", "August", _EU_EN, "Norwegian", "intl"),
    "finland": (24, 36, 48, "September", "September", _EU_EN, "Finnish", "intl"),
    "poland": (24, 36, 48, "October", "October", _EU_EN, "Polish", "intl"),
    "czech-republic": (24, 36, 48, "September", "September", _EU_EN, "Czech", "intl"),
    "hungary": (24, 36, 48, "September", "September", _EU_EN, "Hungarian", "intl"),
    "estonia": (24, 36, 48, "September", "September", _EU_EN, "Estonian", "intl"),
    "united-states": (24, 48, 60, "August", "August", "English", "English", "us"),
    "canada": (24, 48, 48, "September, January", "September", "English", "English", "uk"),
    "australia": (24, 36, 36, "February, July", "February", "English", "English", "uk"),
    "new-zealand": (12, 36, 36, "February, July", "February", "English", "English", "uk"),
    "mexico": (24, 48, 48, "August", "August", "Spanish", "Spanish", "intl"),
    "brazil": (24, 48, 48, "March", "March", "Portuguese", "Portuguese", "intl"),
    "argentina": (24, 60, 48, "March", "March", "Spanish", "Spanish", "intl"),
    "chile": (24, 60, 48, "March", "March", "Spanish", "Spanish", "intl"),
    "colombia": (24, 48, 48, "January, July", "January, July", "Spanish", "Spanish", "intl"),
    "japan": (24, 48, 36, "April, October", "April", _EU_EN, "Japanese", "intl"),
    "south-korea": (24, 48, 48, "March, September", "March", _EU_EN, "Korean", "intl"),
    "china": (24, 48, 48, "September", "September", _EU_EN, "Chinese", "intl"),
    "hong-kong": (12, 48, 36, "September", "September", "English", "English", "uk"),
    "singapore": (12, 48, 48, "August", "August", "English", "English", "uk"),
    "malaysia": (24, 36, 36, "February, September", "September", "English", "English", "uk"),
    "india": (24, 48, 60, "July", "July", "English", "English", "intl"),
    "thailand": (24, 48, 36, "August", "August", "English", "Thai", "intl"),
    "united-arab-emirates": (24, 48, 48, "September, January", "September", "English", "English", "intl"),
    "qatar": (24, 48, 48, "August", "August", "English", "English", "intl"),
    "saudi-arabia": (18, 48, 48, "August", "August", "English", "English", "intl"),
    "israel": (24, 36, 48, "October", "October", _EU_EN, "Hebrew", "intl"),
    "turkey": (24, 48, 48, "September", "September", "English", "English", "intl"),
    "south-africa": (24, 36, 36, "February", "February", "English", "English", "uk"),
    "egypt": (24, 48, 48, "September", "September", "English", "Arabic", "intl"),
    "ghana": (24, 48, 36, "August", "August", "English", "English", "uk"),
    "kenya": (24, 48, 36, "September", "September", "English", "English", "uk"),
    "morocco": (24, 36, 36, "September", "September", "French", "French", "intl"),
    "rwanda": (24, 48, 36, "August", "August", "English", "English", "intl"),
    "nigeria": (24, 48, 36, "September", "September", "English", "English", "uk"),
}

_UK_LAW_BACHELOR = {"united-kingdom", "ireland", "australia", "new-zealand", "south-africa", "hong-kong", "singapore",
                    "malaysia", "india", "ghana", "kenya", "nigeria"}


def title(style, level, key, country_slug):
    """Conventional program title. Returns None where the degree doesn't exist in that system."""
    name, arts = FIELDS[key]
    if level == "P":
        return f"PhD in {name}" if style == "us" else f"PhD {name}"
    if key == "MBA":
        return "MBA" if level == "M" else None
    if key == "LAW":
        if level == "M":
            return "LLM"
        return "LLB Law" if country_slug in _UK_LAW_BACHELOR else (None if style == "us" else "Bachelor of Laws")
    if key == "ARCH":
        return "Master of Architecture" if level == "M" else "Bachelor of Architecture"
    if key == "PH" and level == "M":
        return "Master of Public Health"
    if key == "BUS" and level == "B":
        return "BS in Business Administration" if style == "us" else "BSc Business Administration"
    if level == "M":
        return (f"MA in {name}" if arts else f"MS in {name}") if style == "us" else (f"MA {name}" if arts else f"MSc {name}")
    return (f"BA in {name}" if arts else f"BS in {name}") if style == "us" else (f"BA {name}" if arts else f"BSc {name}")


def parse_offerings(spec):
    """"M:CS,DS|B:ME" -> [("M", "CS"), ("M", "DS"), ("B", "ME")]."""
    out = []
    for group in filter(None, (spec or "").split("|")):
        level, _, keys = group.partition(":")
        out.extend((level.strip(), k.strip()) for k in keys.split(",") if k.strip())
    return out


# Kept free of common search words (e.g. "data", "science"), so every generated program doesn't match them.
DESCRIPTION = ("{level} program in {field} at {university}. This is an unverified demo record based on the subjects "
               "the university teaches: confirm the exact title, curriculum, language of instruction, duration, "
               "intake, fees and entry requirements on the university's official website.")
LEVEL_WORDS = {"M": "A master's", "B": "A bachelor's", "P": "A doctoral"}


# At most this many programs per university and level, taken in the order the offerings are listed
# (each university's most characteristic subjects first). Keeps the demo catalogue within ~1,000 programs.
MAX_PER_LEVEL = {"M": 3, "B": 1, "P": 1}


def build_programs(universities):
    """Program tuples for the seed loop, in the same shape as seed_data.programs.PROGRAMS plus a 9th
    element: requirements (None = not recorded, so pages show "Not listed")."""
    rows, seen = [], set()
    for u in universities:
        per_level = {"M": 0, "B": 0, "P": 0}
        conv = CONVENTIONS[u["country"]]
        m_months, b_months, p_months, m_intake, b_intake, m_lang, b_lang, style = conv
        for level, key in parse_offerings(u["offerings"]):
            name = title(style, level, key, u["country"])
            if name is None or (u["short"], name) in seen or per_level[level] >= MAX_PER_LEVEL[level]:
                continue
            seen.add((u["short"], name))
            per_level[level] += 1
            months = {"M": m_months, "B": b_months, "P": p_months}[level]
            language = {"M": u.get("master_language") or m_lang, "B": u.get("bachelor_language") or b_lang,
                        "P": u.get("master_language") or m_lang}[level]
            intake = {"M": m_intake, "B": b_intake, "P": None}[level]
            description = DESCRIPTION.format(level=LEVEL_WORDS[level], field=FIELDS[key][0], university=u["name"])
            rows.append((u["short"], name, MONTHS_BY_LEVEL[level], FIELDS[key][0], months, language, intake,
                         description, None))
    return rows


def uni(country, name, short, city, website, areas, description, offerings, levels=ALL, featured=False, **extra):
    """One university in the extended catalogue (see module docstring)."""
    return dict(country=country, name=name, short=short, city=city, website=website, areas=areas,
                description=description, offerings=offerings, levels=levels, featured=featured, **extra)


def as_tuple(u):
    """The 9-tuple the seed loop expects for universities."""
    return (u["country"], u["name"], u["short"], u["city"], u["website"], u["areas"], u["levels"], u["featured"],
            u["description"])
