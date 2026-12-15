"""Starter records for Arrival & Student Life in Germany and the United Kingdom.

Every record names the official page it was taken from. Each page was opened and read on 13 December 2026. All records
load as "Awaiting verification". A record with a phone number shows neither the number nor its text until an administrator
has compared it with the page and pressed "Verify", so titles and other records must not repeat emergency numbers. Nothing here is an estimate, a price or a listing. What the pages did not state, or
what could not be opened, has no record: students then read that it is not recorded.

Not recorded on purpose, because the official page could not be opened:
* the police number 110 for the whole of Germany (recorded for Berlin only, from the city's own page),
* Indian missions in both countries, Deutsche Bahn, and the airports of Edinburgh, Glasgow and Birmingham,
* bank accounts and SIM registration rules in Germany and the United Kingdom, apart from what DAAD states.
"""
OPENED = "Read on the page itself on 13 Dec 2026. Compare it with the page before verifying."
GERMAN = OPENED + " The page is in German and was translated by Globify."
BERLIN = OPENED + " The page says it was last edited on 12 January 2022, so check the number with a newer source too."
NEAR = OPENED + " The website is the source for the airport only. The nearby cities were added by Globify."

GOV = "https://www.gov.uk"
GOV_999 = GOV + "/guidance/999-and-112-the-uks-national-emergency-numbers"
GOV_EVISA, GOV_BORDER = GOV + "/evisa", GOV + "/uk-border-control"
GOV_BEFORE = GOV_BORDER + "/before-you-leave-for-the-uk"
GOV_GOODS, GOV_CASH = GOV + "/bringing-goods-into-uk-personal-use", GOV + "/bringing-cash-into-uk"
GOV_VISA, GOV_NINO = GOV + "/student-visa", GOV + "/apply-national-insurance-number"
GOV_RENTING, GOV_DEPOSIT = GOV + "/private-renting", GOV + "/tenancy-deposit-protection"
GOV_RENT, GOV_TAX = GOV + "/prove-right-to-rent", GOV + "/council-tax/discounts-for-full-time-students"
GOV_MOVING = GOV + "/moving-to-uk"
NHS = "https://www.nhs.uk/nhs-services"
NHS_111 = NHS + "/urgent-and-emergency-care-services/when-to-use-111/"
NHS_999 = NHS + "/urgent-and-emergency-care-services/when-to-call-999/"
NHS_GP, NHS_MIND = NHS + "/gps/how-to-register-with-a-gp-surgery/", NHS + "/mental-health-services/"
NHS_PHARMACY = NHS + "/pharmacies/"
UKCISA = "https://www.ukcisa.org.uk/student-advice/"
COUNCIL = "https://study-uk.britishcouncil.org/moving-uk/"
OFCOM = "https://www.ofcom.org.uk/phones-and-broadband/"
RAIL, RAILCARD = "https://www.nationalrail.co.uk/", "https://www.16-25railcard.co.uk/"
TFL = "https://tfl.gov.uk/fares/free-and-discounted-travel/18-plus-student-oyster-photocard"
LOTHIAN, SPT = "https://www.lothianbuses.com/", "https://www.spt.co.uk/"
NEPAL_UK = "https://uk.nepalembassy.gov.np/"
LHR, LGW = "https://www.heathrow.com/", "https://www.gatwickairport.com/"
MAN, BRS = "https://www.manchesterairport.co.uk/", "https://www.bristolairport.co.uk/"

DAAD = "https://www.daad.de/en/studying-in-germany"
DAAD_REGISTER, DAAD_HEALTH = DAAD + "/living-in-germany/registering/", DAAD + "/living-in-germany/health-insurance/"
DAAD_RENT, DAAD_WORK = DAAD + "/living-in-germany/renting/", DAAD + "/work-career/side-jobs/"
EU_112 = "https://digital-strategy.ec.europa.eu/en/policies/112"
BERLIN_POLICE = "https://www.berlin.de/en/tourism/travel-information/1749512-2862820-police.en.html"
ON_CALL = "https://www.116117.de/"
ZOLL_CASH = ("https://www.zoll.de/EN/Private-individuals/Travel/Entering-Germany/Restrictions/Cash/"
             "Entering-Germany-from-non-EU-country/entering-germany-from-non-eu-country.html")
POLICE_ADVICE = "https://www.polizei-beratung.de/"
BVG, MVV, RMV = "https://www.bvg.de/en", "https://www.mvv-muenchen.de/en/", "https://www.rmv.de/c/en/homepage"
NEPAL_DE = "https://de.nepalembassy.gov.np/"
FRA, MUC = "https://www.frankfurt-airport.com/en.html", "https://www.munich-airport.com/"
BER, DUS = "https://ber.berlin-airport.de/en.html", "https://www.dus.com/en"
STR = "https://www.stuttgart-airport.com/en/"

# url -> (source name, how it was read)
SOURCES = {url: ("GOV.UK", OPENED) for url in (
    GOV_999, GOV_EVISA, GOV_BORDER, GOV_BEFORE, GOV_GOODS, GOV_CASH, GOV_VISA, GOV_NINO, GOV_RENTING, GOV_DEPOSIT, GOV_RENT,
    GOV_TAX, GOV_MOVING)}
SOURCES.update({url: ("NHS", OPENED) for url in (NHS_111, NHS_999, NHS_GP, NHS_MIND, NHS_PHARMACY)})
SOURCES.update({url: ("DAAD, German Academic Exchange Service", OPENED)
                for url in (DAAD_REGISTER, DAAD_HEALTH, DAAD_RENT, DAAD_WORK)})
SOURCES.update({
    UKCISA: ("UKCISA, UK Council for International Student Affairs", OPENED), COUNCIL: ("British Council, Study UK", OPENED),
    OFCOM: ("Ofcom", OPENED), RAIL: ("National Rail", OPENED),
    RAILCARD: ("National Rail, 16-25 Railcard", OPENED + " The site announced a move to railcard.co.uk on 14 December 2026, "
               "so update the address."),
    TFL: ("Transport for London", OPENED), LOTHIAN: ("Lothian Buses", OPENED),
    SPT: ("Strathclyde Partnership for Transport", OPENED), NEPAL_UK: ("Embassy of Nepal, London", OPENED),
    EU_112: ("European Commission", OPENED), BERLIN_POLICE: ("Berlin.de, official website of Berlin", BERLIN),
    ON_CALL: ("116117, medical on-call service", GERMAN), ZOLL_CASH: ("German Customs (Zoll)", OPENED),
    POLICE_ADVICE: ("Police crime prevention of the German states and federation", GERMAN),
    BVG: ("BVG, Berlin public transport", OPENED), MVV: ("MVV, Munich transport association", OPENED),
    RMV: ("RMV, Rhine-Main transport association", OPENED), NEPAL_DE: ("Embassy of Nepal, Berlin", OPENED),
    LHR: ("Heathrow Airport", NEAR), LGW: ("Gatwick Airport", NEAR), MAN: ("Manchester Airport", NEAR),
    BRS: ("Bristol Airport", NEAR), FRA: ("Frankfurt Airport", NEAR), MUC: ("Munich Airport", NEAR),
    BER: ("Berlin Brandenburg Airport", NEAR), DUS: ("Düsseldorf Airport", NEAR), STR: ("Stuttgart Airport", NEAR)})

NON_EU_DE = "Students from outside the EU, Iceland, Liechtenstein, Norway and Switzerland"
ENGLAND = "England"

# Each destination: airports (code, name, city, also serves, url); guides (section, title, detail, url[, options]) with the
# options city, nationality (ISO code), audience and phone; tasks (checklist, group, title, detail, day, link, url).
DESTINATIONS = (
    dict(
        country="germany",
        airports=(("FRA", "Frankfurt Airport", "Frankfurt am Main", "Mannheim, Heidelberg", FRA),
                  ("MUC", "Munich Airport", "Munich", None, MUC),
                  ("BER", "Berlin Brandenburg Airport", "Berlin", None, BER),
                  ("DUS", "Düsseldorf Airport", "Düsseldorf", "Aachen", DUS),
                  ("STR", "Stuttgart Airport", "Stuttgart", "Karlsruhe", STR)),
        guides=(
            ("emergency.general", "European emergency number", "Free of charge from fixed and mobile phones, everywhere in the EU. "
             "The operator connects you with an ambulance, the fire brigade or the police. In many countries operators also "
             "answer in English.", EU_112, {"phone": "112"}),
            ("emergency.police", "Police in Berlin", "Call only if you or someone else is in danger. Calls are free. The "
             "operator asks what happened, where, and who is calling. After an accident with injuries call 112.",
             BERLIN_POLICE, {"city": "Berlin", "phone": "110"}),
            ("emergency.medical", "Medical on-call service", "For an illness that cannot wait until the doctor's next opening "
             "hours but is not life-threatening. Day and night, free with a German phone contract. It does not cover "
             "dentists.", ON_CALL, {"phone": "116117"}),
            ("emergency.embassy", "Embassy of Nepal in Berlin", "Guerickestrasse 27, 10587 Berlin. Contact details and notices "
             "are on its website.", NEPAL_DE, {"nationality": "NP"}),

            ("official.address", "Register your address within two weeks", "After you find a room or flat, go to the residents' "
             "registration office (Einwohnermeldeamt) within two weeks. Bring your passport, with the visa where required, and "
             "the tenancy agreement or the landlord's confirmation that you moved in. Some offices also want your certificate "
             "of matriculation: ask the International Office.", DAAD_REGISTER),
            ("official.permit", "Apply for a residence permit", "Report to the foreigners' office (Ausländerbehörde). DAAD "
             "lists: passport, certificate of matriculation, registration certificate, proof of sufficient funds, health "
             "insurance and a fee. The card can take several months.", DAAD_REGISTER, {"audience": NON_EU_DE}),

            ("airport.customs", "Declare cash of 10,000 euros or more", "If you enter from a country outside the EU with cash "
             "worth 10,000 euros or more, declare it in writing to customs without being asked. At an airport, hand in the "
             "form at the red exit. The declaration is free.", ZOLL_CASH, {"audience": "Travellers from outside the EU"}),

            ("accommodation.residence", "Student residences", "Student residences are often the most affordable option and in "
             "high demand. Contact the student services (Studierendenwerk) of your city. You can often register while you "
             "apply for your degree programme.", DAAD_RENT),
            ("accommodation.temporary", "If you have no room when the semester starts", "DAAD names interim lets, hostels, youth "
             "hostels and bed and breakfasts. In some cities student services and student communities offer beds for the first "
             "days.", DAAD_RENT),
            ("accommodation.agreement", "Understand the rent before you sign", "Kaltmiete is the basic rent. Nebenkosten are "
             "utility costs such as waste collection and water, often also heating. Together they are the Warmmiete. Ask "
             "whether internet and electricity are extra. Many landlords want a SCHUFA credit report, a guarantee or proof "
             "that you can pay.", DAAD_RENT),
            ("accommodation.deposit", "Deposit (Kaution)", "Usually three times the monthly basic rent. It is due only after "
             "the tenancy agreement is signed and is returned when you move out and leave the flat in good condition.",
             DAAD_RENT),
            ("accommodation.scams", "Warning signs of a false offer", "A price that is too good, perfect photos, a landlord who "
             "is abroad, bank details outside Germany, a key sent against payment, or pressure to pay or sign at once. View the "
             "room in person or by video, pay nothing in advance and be careful with copies of your ID. Viewing and "
             "reservation fees are not common.", DAAD_RENT),

            ("transport.overview", "Berlin: BVG", "Connections, network maps, disruptions and tickets for Berlin's buses, trams, "
             "underground and ferries.", BVG, {"city": "Berlin"}),
            ("transport.overview", "Munich: MVV", "Connections, network maps and tickets for Munich and the region.", MVV,
             {"city": "Munich"}),
            ("transport.overview", "Frankfurt: RMV", "Timetables and tickets for buses and trains in Frankfurt and the "
             "Rhine-Main region.", RMV, {"city": "Frankfurt am Main"}),

            ("banking.address", "You need your registration certificate", "DAAD says you cannot open a bank account until you "
             "have registered your address. Each bank decides which other documents it wants.", DAAD_REGISTER),
            ("banking.cards", "Cash is common", "Many people pay small amounts in cash. Paying by card or smartphone is common "
             "too.", DAAD_REGISTER),
            ("banking.fraud", "Police advice on fraud", "The police explain current scams, for example with cards, online "
             "orders, messages and false police officers. The page is in German.", POLICE_ADVICE),

            ("health.insurance", "Health insurance is compulsory", "Everybody in Germany must have health insurance. You prove "
             "suitable cover when you enrol or, depending on your country, already with the visa application.", DAAD_HEALTH),
            ("health.doctor", "See a general practitioner first", "A general practitioner (Hausarzt) treats you or refers you to "
             "a specialist. Say which insurance you have when you book. The International Office can help if language is a "
             "problem.", DAAD_HEALTH),
            ("health.pharmacy", "Pharmacies", "You get medicines at a pharmacy (Apotheke). Some that are sold freely in your "
             "country may need a prescription here. Ask the pharmacist.", DAAD_HEALTH),
            ("health.procedure", "Urgent or emergency?", "If you need treatment at once, call the emergency services. In an "
             "emergency, at night and at weekends you can also go to a hospital. If it is urgent but not an emergency, DAAD "
             "refers you to the medical on-call service. The numbers are in the emergency center.", DAAD_HEALTH),

            ("work.hours", "140 full days or 280 half days a year", "More than that needs permission from the Federal Employment "
             "Agency and the foreigners' office. Work as an academic assistant has no limit of days, but you must tell the "
             "foreigners' office. DAAD warns that breaking these rules can lead to deportation.", DAAD_WORK,
             {"audience": NON_EU_DE}),
            ("work.eligibility", "Self-employed work needs permission", "Freelance or self-employed work is possible only if the "
             "foreigners' office permits it.", DAAD_WORK, {"audience": NON_EU_DE}),
            ("work.search", "Where to look", "DAAD names the job exchanges of the Federal Employment Agency, student services, "
             "university websites and notice boards. Ask your institute about jobs as an academic assistant.", DAAD_WORK),
        ),
        tasks=(
            ("setup", None, "Register your address", "Within two weeks of finding a room or flat, at the residents' registration "
             "office.", 7, "official", DAAD_REGISTER),
            ("setup", None, "Apply for your residence permit", "Not needed for students from the EU, Iceland, Liechtenstein, "
             "Norway and Switzerland. Everybody else applies at the foreigners' office.", 14, "official", DAAD_REGISTER),
        )),
    dict(
        country="united-kingdom",
        airports=(("LHR", "Heathrow Airport", "London", "Oxford", LHR), ("LGW", "Gatwick Airport", "London", None, LGW),
                  ("MAN", "Manchester Airport", "Manchester", "Leeds", MAN), ("BRS", "Bristol Airport", "Bristol", None, BRS)),
        guides=(
            ("emergency.general", "National emergency number", "The UK's national emergency number. The agent asks which service you "
             "need: police, ambulance, fire or coastguard.", GOV_999, {"phone": "999"}),
            ("emergency.general", "European emergency number in the UK", "Works in the UK in the same way as 999.", GOV_999, {"phone": "112"}),
            ("emergency.medical", "NHS urgent medical help", "When you think you need medical help right now and are not sure where to go. Also "
             "for urgent mental health and dental problems. 111 is online too. For a life-threatening emergency call 999.",
             NHS_111, {"phone": "111"}),
            ("emergency.embassy", "Embassy of Nepal in London", "12A Kensington Palace Gardens, London W8 4QU. Contact details "
             "and notices are on its website.", NEPAL_UK, {"nationality": "NP"}),
            ("emergency.instructions", "What you are asked when you call for an ambulance", "Where the emergency is, what has "
             "happened and your phone number. Stay with the person, and call again if their condition or your location "
             "changes.", NHS_999),

            ("official.permit", "Set up access to your eVisa", "An eVisa is the online record of your immigration status. You "
             "see it with a UK Visas and Immigration (UKVI) account, which is free. With it you get a share code to prove your "
             "status, for example for a job or a rented home. Add your passport details before you travel.", GOV_EVISA),
            ("official.number", "National Insurance number", "Apply if you plan to work. You can apply only once you are in the "
             "UK and must have the right to work. You can start work before the number arrives if you can prove that right.",
             GOV_NINO),
            ("official.other", "Council Tax", "A household in which everybody is a full-time student does not pay it. The course "
             "must last at least one year with at least 21 hours of study a week. If you get a bill, apply for the exemption.",
             GOV_TAX, {"audience": "Full-time students"}),

            ("airport.immigration", "At the border", "Your identity document is checked when you arrive. It should be valid for "
             "your whole stay. Do not travel before the start date on your visa.", GOV_VISA),
            ("airport.customs", "What you must declare", "Goods over your allowance, goods that are banned or restricted, and "
             "goods you plan to sell. You can declare goods online from five days before you arrive.", GOV_GOODS),
            ("airport.customs", "Declare cash of £10,000 or more", "Applies when you carry it into England, Scotland or Wales "
             "from outside the UK. Northern Ireland has its own rule of 10,000 euros. You can declare from 72 hours before you "
             "travel, or at customs when you arrive.", GOV_CASH),

            ("accommodation.university", "Ask your university's accommodation team", "Most UK universities and colleges have a "
             "team for accommodation.", COUNCIL),
            ("accommodation.private", "Prove your right to rent", "Before you rent in England you show the landlord a share code "
             "or your original immigration documents. This check does not exist in Scotland, Wales or Northern Ireland.",
             GOV_RENT, {"audience": ENGLAND}),
            ("accommodation.agreement", "Find out which tenancy you have", "Your rights depend on the type of tenancy. Student "
             "housing and living with your landlord can have different rules from an ordinary rented home.", GOV_RENTING),
            ("accommodation.deposit", "Your deposit must be protected", "With an assured periodic tenancy, the landlord must put "
             "your deposit in a government-approved scheme within 30 days. Scotland and Northern Ireland have their own "
             "schemes. The same scheme decides if you disagree about the deposit.", GOV_DEPOSIT,
             {"audience": "England and Wales"}),

            ("transport.bus_train", "National Rail", "Official train times, tickets and disruptions for Great Britain.", RAIL),
            ("transport.discount", "16-25 Railcard", "A third off most rail tickets for people aged 16 to 25 and for mature "
             "students. You buy the card first. Its price is on the website.", RAILCARD),
            ("transport.discount", "18+ Student Oyster photocard", "Discounted travel for students aged 18 or over who live in a "
             "London borough.", TFL, {"city": "London"}),
            ("transport.overview", "Edinburgh: Lothian Buses", "Journey planner, next buses and tickets for Edinburgh and the "
             "area.", LOTHIAN, {"city": "Edinburgh"}),
            ("transport.metro", "Glasgow: SPT", "Runs the Glasgow Subway. Tickets, smartcards and timetables.", SPT,
             {"city": "Glasgow"}),

            ("connectivity.networks", "Check coverage before you choose", "Ofcom, the regulator, has an official checker for "
             "mobile and broadband coverage at your address, and advice on saving money and complaints.", OFCOM),

            ("health.doctor", "Register with a GP surgery", "Free for everybody in England, usually close to where you live. Most "
             "surgeries let you register online. It usually takes up to five days. Scotland, Wales and Northern Ireland have "
             "their own health services.", NHS_GP, {"audience": ENGLAND}),
            ("health.pharmacy", "Find a pharmacy", "Pharmacists help with minor illnesses and newly prescribed medicines.",
             NHS_PHARMACY),
            ("health.wellbeing", "Mental health services", "You can refer yourself for NHS talking therapies without a "
             "diagnosis. For urgent help the NHS has a phone line and an online service. If somebody is in danger, call the "
             "emergency services. The numbers are in the emergency center.", NHS_MIND, {"audience": ENGLAND}),

            ("work.eligibility", "What a Student visa allows", "Whether and how much you may work depends on your course and on "
             "term time. You are told with your visa decision. Self-employed work and work as a professional sportsperson are "
             "not allowed.", GOV_VISA, {"audience": "Student visa holders"}),
            ("work.resources", "Independent advice for international students", "UKCISA explains working in the UK, tax and visa "
             "conditions, and answers questions by phone.", UKCISA),
        ),
        tasks=(
            ("before", "documents", "Set up your UKVI account and link your passport", "You need it to see your eVisa. Link the "
             "passport you travel with.", -14, "visa", GOV_EVISA),
            ("setup", None, "Apply for a National Insurance number if you plan to work", "Only possible once you are in the UK.",
             21, "work", GOV_NINO),
            ("setup", None, "Check whether your household is exempt from Council Tax", "Applies when everybody in the home is a "
             "full-time student.", 14, "official", GOV_TAX),
        )),
)
