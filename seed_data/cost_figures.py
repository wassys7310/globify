"""Official cost figures for the Cost & Budget Planner, each with its source. Unlike the rest of seed_data these are
not demo data: every amount is what a government page stated when it was looked up on 13 December 2026.

They are the minimum living-cost funds one adult higher-education student must show for a student visa or permit.
They are not averages, and real costs can be higher. They load as "Not yet verified": an administrator opens the
source and presses "Mark verified today" in Admin > Cost figures. Amounts change, usually once a year.

(country slug, amount, currency, period, source name, source URL, note)
"""
PROOF_OF_FUNDS = (
    ("united-kingdom", 1203, "GBP", "month", "GOV.UK, Student visa: money you need", "https://www.gov.uk/student-visa/money",
     "Courses outside London. Courses in London: £1,570 per month. The visa rule asks for up to 9 months."),
    ("canada", 23448, "CAD", "year", "Government of Canada, proof of financial support",
     "https://www.canada.ca/en/immigration-refugees-citizenship/services/study-canada/study-permit/get-documents/financial-support.html",
     "One person outside Quebec, applications from 1 September 2026. Tuition and transportation are not included."),
    ("sweden", 10656, "SEK", "month", "Swedish Migration Agency",
     "https://www.migrationsverket.se/en/you-want-to-apply/study/higher-education.html", "Applications made in 2026."),
    ("netherlands", 1130.77, "EUR", "month", "Immigration and Naturalisation Service (IND)",
     "https://ind.nl/en/required-amounts-income-requirements", "Higher professional education or university, 2026."),
    ("new-zealand", 20000, "NZD", "year", "Immigration New Zealand, student fund requirements",
     "https://www.immigration.govt.nz/process-to-apply/applying-for-a-visa/providing-evidence-and-documents-to-support-your-visa-application/student-fund-requirements/",
     "Tertiary study of one year or more. Tuition and travel are separate."),
    ("norway", 170368, "NOK", "year", "Norwegian Directorate of Immigration (UDI)",
     "https://www.udi.no/en/want-to-apply/studies/studietillatelse/",
     "University or university college, for one academic year (NOK 15,488 per month)."),
    ("france", 877.50, "EUR", "month", "Campus France",
     "https://www.japon.campusfrance.org/fr/modification-du-montant-des-ressources-exigees-pour-les-demandes-de-visa-etudiant-a-compter-du-1er",
     "Applications filed from 1 August 2026."),
    ("germany", 992, "EUR", "month", "Federal Foreign Office, blocked account",
     "https://www.auswaertiges-amt.de/en/sperrkonto-388600", "€11,904 per year in a blocked account."),
    ("australia", 29710, "AUD", "year", "Department of Home Affairs, Student visa (subclass 500)",
     "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/student-500",
     "12 months of living costs. Travel, course fees and health cover are separate."),
    ("ireland", 10000, "EUR", "year", "Irish Immigration Service Delivery",
     "https://www.irishimmigration.ie/reminder-on-student-finance-requirements-from-30-june-2025/",
     "Courses of one year or longer, for each year."),
)
