"""Structured country facts for the demo catalogue that are stable and certain:

* CURRENCY: the ISO 4217 currency of each destination.
* LINK_CATEGORIES_BY_LABEL: what each seeded official link IS (an immigration authority, a ministry,
  a study portal...). This describes the link; it adds no new claims. Unlisted labels are "Education".

Nothing here states fees, visa rules, work limits or deadlines. Those belong in CountryInfo records,
added by an administrator from the official source, with a verification date.
"""

CURRENCY = {
    "italy": "EUR", "germany": "EUR", "france": "EUR", "netherlands": "EUR", "sweden": "SEK", "finland": "EUR",
    "united-kingdom": "GBP", "ireland": "EUR", "canada": "CAD", "australia": "AUD", "austria": "EUR",
    "belgium": "EUR", "spain": "EUR", "portugal": "EUR", "switzerland": "CHF", "denmark": "DKK", "norway": "NOK",
    "poland": "PLN", "czech-republic": "CZK", "hungary": "HUF", "estonia": "EUR", "united-states": "USD",
    "mexico": "MXN", "brazil": "BRL", "argentina": "ARS", "chile": "CLP", "colombia": "COP", "new-zealand": "NZD",
    "japan": "JPY", "south-korea": "KRW", "china": "CNY", "hong-kong": "HKD", "singapore": "SGD", "malaysia": "MYR",
    "india": "INR", "thailand": "THB", "united-arab-emirates": "AED", "qatar": "QAR", "saudi-arabia": "SAR",
    "israel": "ILS", "turkey": "TRY", "south-africa": "ZAR", "egypt": "EGP", "ghana": "GHS", "kenya": "KES",
    "morocco": "MAD", "rwanda": "RWF", "nigeria": "NGN",
}

LINK_CATEGORIES_BY_LABEL = {
    # Immigration authorities and their student-visa pages
    "UK Student visa (GOV.UK)": "Immigration", "Irish Immigration Service": "Immigration",
    "Study in Canada (IRCC)": "Immigration", "Department of Home Affairs": "Immigration",
    "Study in the States (Department of Homeland Security)": "Immigration", "Immigration New Zealand": "Immigration",
    "Immigration Department": "Immigration", "Immigration & Checkpoints Authority (Student's Pass)": "Immigration",
    # Scholarship programs
    "Türkiye Scholarships": "Scholarships",
    # Ministries, councils and government agencies
    "Ministry of University and Research": "Government", "Make it in Germany": "Government",
    "State Secretariat for Education, Research and Innovation": "Government",
    "Directorate-General for Higher Education": "Government", "Education Bureau": "Government",
    "Ministry of Education": "Government", "Council for Higher Education": "Government",
    "Council of Higher Education (YÖK)": "Government", "Department of Higher Education and Training": "Government",
    "Indian Council for Cultural Relations": "Government",
    "Mexican Agency for International Development Cooperation (AMEXCID)": "Government",
}


def categorised(links):
    """Add a category to each "Label|URL" line that doesn't have one."""
    out = []
    for line in (links or "").splitlines():
        parts = line.split("|")
        if len(parts) == 2:
            line = f"{line}|{LINK_CATEGORIES_BY_LABEL.get(parts[0].strip(), 'Education')}"
        out.append(line)
    return "\n".join(out) or None
