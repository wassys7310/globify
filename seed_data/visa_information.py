"""Starter records for the Visa Center: student visas for Indian and Nepalese nationals to Germany and the United Kingdom.

Every record names the official page it was taken from, looked up on 13 December 2026, and loads as "Awaiting
verification". An administrator opens the page, compares the text and presses "Verify". Nothing here is an estimate:
where a page did not state something, or pages disagree, the record says so or does not exist.

How the pages were read matters, so it is stored in the administrator notes:
* GOV.UK and DAAD pages were opened and read.
* The websites of the German missions could not be opened by the tool used. Those records come from the text of the
  mission's page or checklist as shown by a search engine, so they need an especially careful check.

Country-wide proof-of-funds amounts are not repeated here. The financial rules leave the amount empty, and the Visa
Center shows the figure of the Cost & Budget Planner (seed_data/cost_figures.py).
"""
OPENED = "Read on the page itself on 13 Dec 2026. Compare it with the page before verifying."
INDEXED = ("The page could not be opened on 13 Dec 2026. This text comes from a search engine's copy of it. Open the page "
           "and compare every detail before verifying.")

GOV = "https://www.gov.uk/student-visa"
GOV_MONEY = GOV + "/money"
GOV_DOCS = GOV + "/documents-you-must-provide"
GOV_ENGLISH = GOV + "/knowledge-of-english"
GOV_APPLY = GOV + "/apply-online"
GOV_COURSE = GOV + "/course"
GOV_TIMES = "https://www.gov.uk/guidance/visa-processing-times-applications-outside-the-uk"
GOV_EVIDENCE = "https://www.gov.uk/guidance/financial-evidence-for-student-and-child-student-route-applicants"
GOV_IHS = "https://www.gov.uk/healthcare-immigration-application/how-much-pay"
GOV_TB = "https://www.gov.uk/tb-test-visa"
GOV_TB_LIST = "https://www.gov.uk/tb-test-visa/countries-where-you-need-a-tb-test-to-enter-the-uk"

DAAD = "https://www.daad.de/en/studying-in-germany/living-in-germany"
DAAD_VISA, DAAD_MONEY = DAAD + "/visa/", DAAD + "/finances/"
DAAD_HEALTH, DAAD_REGISTER = DAAD + "/health-insurance/", DAAD + "/registering/"

INDIA_PAGE = "https://india.diplo.de/in-en/service/2756350-2756350"
INDIA_LIST = "https://india.diplo.de/resource/blob/2667080/85ccf154e38cd7c5c36721503a49774c/infostudents-data.pdf"
NEPAL_PAGE = "https://kathmandu.diplo.de/np-en/service/01-visaeinreise/2225320-2225320"
NEPAL_LIST = "https://kathmandu.diplo.de/resource/blob/1788692/b9b4dfbe10df74e88aa11e36364d9721/student-visa-checklist-data.pdf"

# url -> (source name, how it was read)
SOURCES = {url: ("GOV.UK", OPENED) for url in (GOV, GOV_MONEY, GOV_DOCS, GOV_ENGLISH, GOV_APPLY, GOV_COURSE, GOV_TIMES,
                                               GOV_EVIDENCE, GOV_IHS, GOV_TB, GOV_TB_LIST)}
SOURCES.update({url: ("DAAD, German Academic Exchange Service", OPENED)
                for url in (DAAD_VISA, DAAD_MONEY, DAAD_HEALTH, DAAD_REGISTER)})
SOURCES.update({INDIA_PAGE: ("German Missions in India", INDEXED),
                INDIA_LIST: ("German Missions in India, student checklist", INDEXED),
                NEPAL_PAGE: ("German Embassy Kathmandu", INDEXED),
                NEPAL_LIST: ("German Embassy Kathmandu, student checklist", INDEXED)})

# Each category: country slug, name, description, url; routes {nationality: (result, summary, url)};
# rules (nationality or None, section, title, detail, url[, amount, currency]);
# documents (nationality or None, type, title, detail, url[, condition]); finances.
CATEGORIES = (
    dict(
        country="germany", name="National visa for studies", url=DAAD_VISA,
        description="For study stays longer than three months. DAAD describes a student visa for people who already have a "
                    "place, and a prospective student visa, valid for up to nine months, for people who are still waiting "
                    "for admission or an entrance exam. A short-stay (Schengen) or tourist visa cannot be turned into a "
                    "student visa later.",
        routes={
            "IN": ("unclear", "The German Missions in India publish a national visa checklist for students. DAAD says that "
                              "whether you need a visa depends on your nationality and length of stay. Confirm it with "
                              "the mission.", INDIA_PAGE),
            "NP": ("unclear", "The German Embassy in Kathmandu publishes a study visa page and checklist. DAAD says that "
                              "whether you need a visa depends on your nationality and length of stay. Confirm it with "
                              "the embassy.", NEPAL_PAGE)},
        rules=(
            (None, "eligibility", "Proof of sufficient funds", "You must show that you can pay for your stay when you apply "
             "for the visa.", DAAD_MONEY),
            (None, "eligibility", "Health insurance cover", "Everybody in Germany must have health insurance.", DAAD_HEALTH),
            (None, "insurance", "Cover for your studies", "International students must show suitable cover by the time they "
             "enrol or, depending on the country, already with the visa application.", DAAD_HEALTH),
            (None, "procedure", "Apply online where this is offered, otherwise at the German mission",
             "Where available, the application is made online at digital.diplo.de. Otherwise apply at the German embassy or "
             "consulate.", DAAD_VISA),
            (None, "procedure", "Apply early", "DAAD says that processing can sometimes take months.", DAAD_VISA),
            (None, "after", "Register your address", "Go to the residents' registration office within two weeks of finding "
             "accommodation. Bring your passport with the visa, and the tenancy agreement or the landlord's confirmation.",
             DAAD_REGISTER),
            (None, "after", "Apply for a residence permit", "Students from outside the EU and EEA report to the foreigners' "
             "office and apply for a residence permit. DAAD lists: passport, certificate of matriculation, registration "
             "certificate, proof of funds and health insurance. The fee is up to 100 EUR and the card can take several "
             "months.", DAAD_REGISTER),
            ("IN", "eligibility", "APS certificate", "If you finished school, studied or graduated in India, you almost always "
             "need a certificate from the Academic Evaluation Centre (APS). Exceptions named by the mission include PhD and "
             "postdoctoral studies and scholarships from German or EU public funds.", INDIA_PAGE),
            ("IN", "admission", "Language certificate", "A German or English certificate that is not older than one year, "
             "unless your admission letter already confirms sufficient language skills. Duolingo, Pearson PTE and the TOEFL "
             "Home Edition are not recognised for applications in India.", INDIA_LIST),
            ("IN", "processing", "Six to eight weeks", "Stated in the mission's student checklist of September 2024, because "
             "the application is forwarded to the authorities in Germany.", INDIA_LIST),
            ("NP", "admission", "Language certificate", "Needed only if your university asks for one. The embassy accepts "
             "certificates from the providers it names. The certificate must be handed in with the application, not later.",
             NEPAL_PAGE),
            ("NP", "procedure", "Hand in a complete application", "Only applications with complete documents are accepted. "
             "Documents must be in German or English, or come with a certified translation.", NEPAL_PAGE),
            ("NP", "fee", "Visa fee", "About 75 EUR, paid in cash in Nepalese rupees. Holders of a scholarship from public "
             "funds, for example from DAAD, do not pay it.", NEPAL_PAGE, 75, "EUR"),
            ("NP", "processing", "The embassy's pages give different times", "The checklist says about 8 to 10 weeks. Other "
             "versions of the embassy's study visa page give shorter times. Ask the embassy for the current one.", NEPAL_LIST),
            ("NP", "appointment", "Book online", "You need an appointment booked online, and you are let in only at the booked "
             "time. If you are late, you have to book a new appointment.", NEPAL_PAGE),
            ("NP", "insurance", "Insurance and flight", "The embassy asks for health insurance and the flight reservation "
             "only after the visa is approved.", NEPAL_PAGE),
        ),
        documents=(
            ("IN", "passport", "Passport", "Issued within the last 10 years, with at least two empty pages. Also a copy of the "
             "data page.", INDIA_LIST),
            ("IN", "application_form", "Signed application form and declaration", "Two copies.", INDIA_LIST),
            ("IN", "photos", "Three identical biometric photographs", None, INDIA_LIST),
            ("IN", "other", "APS certificate", "From the Academic Evaluation Centre (APS).", INDIA_LIST,
             "You studied or finished school in India and no exception applies"),
            ("IN", "admission_letter", "Letter of admission", "From the university, preparatory college or language school. It "
             "must state the language of instruction.", INDIA_LIST),
            ("IN", "financial_proof", "Proof of funds", "A blocked account, a formal commitment by a sponsor, or a German or "
             "EU scholarship.", INDIA_LIST),
            ("IN", "transcripts", "Academic records", "Bachelor: mark sheets of classes 10 and 12 and any university records. "
             "Master or PhD: previous degree and the mark sheets of each semester.", INDIA_LIST),
            ("IN", "language_test", "Language certificate", "German or English, not older than one year.", INDIA_LIST,
             "Your admission letter does not confirm your language skills"),
            ("IN", "other", "Proof that tuition fees are paid", None, INDIA_LIST, "Your programme charges tuition fees"),
            ("IN", "other", "Curriculum vitae", None, INDIA_LIST),
            ("IN", "other", "Signed motivation letter", None, INDIA_LIST),
            ("IN", "insurance", "Travel health insurance", "For the first 90 days.", INDIA_LIST),
            ("NP", "passport", "Valid passport", "With copies of the data page.", NEPAL_LIST),
            ("NP", "application_form", "Visa application forms and signed declaration", "The checklist asks for two forms. "
             "Another page of the embassy asks for the VIDEX form. Check which one applies.", NEPAL_LIST),
            ("NP", "photos", "Recent biometric passport photographs", "The embassy's pages ask for different numbers of "
             "photographs. Check the current page.", NEPAL_LIST),
            ("NP", "admission_letter", "Proof of admission", None, NEPAL_LIST),
            ("NP", "other", "Citizenship certificate", "With copies.", NEPAL_LIST),
            ("NP", "other", "Birth certificate", "With copies.", NEPAL_LIST),
            ("NP", "other", "Motivation letter", "Written by you, explaining why you want to study in Germany.", NEPAL_LIST),
            ("NP", "certificates", "School leaving and higher secondary certificates", None, NEPAL_LIST),
            ("NP", "transcripts", "Proof of previous studies", None, NEPAL_LIST, "You studied before"),
            ("NP", "language_test", "Language certificate", None, NEPAL_LIST, "Your university asks for it"),
            ("NP", "financial_proof", "Proof of financing", "A scholarship, a sponsorship letter or proof of financial "
             "means.", NEPAL_LIST),
            ("NP", "insurance", "Health insurance", None, NEPAL_PAGE, "After approval, when the embassy asks for it"),
        ),
        finances=(
            ("IN", INDIA_LIST, ("Blocked account (Sperrkonto)", "Formal commitment by a sponsor (Verpflichtungserklärung)",
                                "Scholarship from Germany or the EU"),
             "If your programme charges tuition fees, the checklist asks for proof of payment.",
             "A scholarship from German or EU public funds is listed as proof."),
            ("NP", NEPAL_PAGE, ("Scholarship", "Sponsorship letter", "Proof of financial means"),
             None, "A scholarship is listed as proof. A blocked account is not required when you apply, but the embassy can "
                   "ask for one during the process."),
        )),
    dict(
        country="united-kingdom", name="Student visa", url=GOV,
        description="For people aged 16 or over with a place on a course at a licensed student sponsor. Applicants aged 16 or "
                    "17 may be able to use the Child Student visa instead.",
        routes={code: ("unclear", "GOV.UK describes the Student visa for people from outside the UK. Use its visa checker to "
                       f"confirm that this visa applies to you. {name} is not on the list of nationalities that can leave out "
                       "the financial or the English evidence.", GOV)
                for code, name in (("IN", "India"), ("NP", "Nepal"))},
        rules=(
            (None, "eligibility", "A place with a licensed student sponsor", "You need an unconditional offer and a "
             "Confirmation of Acceptance for Studies (CAS) from the education provider.", GOV_COURSE),
            (None, "eligibility", "Enough money", "You must be able to support yourself and pay for your course.", GOV),
            (None, "eligibility", "Knowledge of English", "You must be able to speak, read, write and understand English.", GOV),
            (None, "eligibility", "Parental consent if you are 16 or 17", "You need your parents' consent and must show "
             "evidence of it when you apply.", GOV),
            (None, "admission", "English level", "Degree level or above: equivalent to CEFR level B2. Below degree level: B1. "
             "A higher education provider can assess your English itself for a degree-level course.", GOV_ENGLISH),
            (None, "admission", "Use your CAS in time", "Apply within 6 months of receiving your CAS.", GOV_COURSE),
            (None, "insurance", "Immigration health surcharge", "Students pay £776 per year as part of the application when "
             "they apply from outside the UK for more than 6 months.", GOV_IHS),
            (None, "fee", "Application from outside the UK", "Per person. The health surcharge is extra.", GOV, 558, "GBP"),
            (None, "processing", "Usually within 3 weeks from outside the UK", "Counted from the day you prove your identity "
             "and submit your documents. It can take longer, for example if more evidence or an interview is needed.", GOV_TIMES),
            (None, "procedure", "Apply online", "From outside the UK you can apply up to 6 months before your course starts.",
             GOV),
            (None, "procedure", "Prove your identity", "With the UK Immigration: ID Check app, or at a visa application "
             "centre. You are told which one when you apply.", GOV_APPLY),
            (None, "appointment", "Visa application centre", "Only if you are told to go there. Most centres offer free "
             "appointments within 5 working days. Some charge for a standard appointment.", GOV_APPLY),
            (None, "biometrics", "Fingerprints and a photograph, or the ID Check app", "Taken at the visa application centre if "
             "you cannot use the app.", GOV_APPLY),
            (None, "interview", "Only in some cases", "GOV.UK names an interview as one reason why you may be contacted after "
             "applying.", GOV_APPLY),
            (None, "after", "Access your eVisa", "You get a digital record of your status. Create a UKVI account and link the "
             "passport you will travel with.", GOV_APPLY),
            (None, "after", "When you can travel", "Not before the start date on your visa. You can arrive up to 1 week before "
             "a course of 6 months or less, or up to 1 month before a longer course.", GOV),
            ("IN", "eligibility", "Tuberculosis test for India", "India is on the list of countries where a test is needed. It "
             "applies if you are coming for 6 months or more and lived in a listed country for 6 months or more within the "
             "last 6 months.", GOV_TB_LIST),
            ("NP", "eligibility", "Tuberculosis test for Nepal", "Nepal is on the list of countries where a test is needed. It "
             "applies if you are coming for 6 months or more and lived in a listed country for 6 months or more within the "
             "last 6 months.", GOV_TB_LIST),
        ),
        documents=(
            (None, "passport", "Current passport or other valid travel document", None, GOV_DOCS),
            (None, "admission_letter", "Confirmation of Acceptance for Studies (CAS)", "The reference number from your "
             "education provider.", GOV_DOCS),
            (None, "financial_proof", "Proof of money", "Depends on your circumstances. See the financial requirements.",
             GOV_DOCS),
            (None, "language_test", "Proof of English", "For example an approved Secure English Language Test.", GOV_ENGLISH,
             "Your sponsor has not assessed your English and no exception applies"),
            (None, "other", "Tuberculosis test certificate", "From a clinic approved by the Home Office. Valid for 6 months "
             "from the date of the x-ray.", GOV_TB, "You come for 6 months or more and lived in a listed country"),
            (None, "other", "ATAS certificate", None, GOV_DOCS, "Your course and nationality require it"),
            (None, "scholarship", "Written consent from your financial sponsor", None, GOV_DOCS,
             "A sponsor paid your fees and living costs in the last 12 months"),
            (None, "other", "Parental consent and proof of relationship", None, GOV_DOCS, "You are under 18"),
        ),
        finances=(
            (None, GOV_EVIDENCE, ("Your own money", "A parent's money, with a letter of agreement",
                                  "A partner's money, if they are in the UK or apply at the same time",
                                  "A student loan from a government or regulated scheme", "Official financial sponsorship"),
             "You need your course fee for one academic year, up to 9 months. The amount is on your CAS. The money must be "
             "held for 28 days in a row, ending no more than 31 days before you apply.",
             "Official sponsorship is accepted. It must be on your CAS or confirmed in a letter from the sponsor."),
        )),
)

# (topic, question, guidance). Written for Globify as practice material, not official questions.
QUESTIONS = (
    ("general", "Please introduce yourself and tell me about your education so far.",
     "Two or three sentences are enough: your latest qualification, your field, and what you want to study next. The facts "
     "must match your certificates."),
    ("general", "Have you travelled abroad before, or been refused a visa?",
     "Answer truthfully. A refusal you hide is a bigger problem than one you explain. Say what has changed since then."),
    ("general", "When does your course start, and how long does it last?",
     "Know your start date, course length and arrival deadline. Check them against your admission letter."),
    ("purpose", "Why do you want to study in this country?",
     "Give reasons that are true for you, such as a course structure, a research area or the language. Avoid praise that "
     "would fit any country."),
    ("purpose", "Why did you choose this course?",
     "Connect it to what you studied or worked on before. If you are changing field, explain why."),
    ("purpose", "Why do you not study this subject at home?",
     "Compare honestly. You do not need to speak badly about universities in your country."),
    ("university", "Why did you choose this university?",
     "Name something specific: a module, a laboratory, a professor's research, the fees or the location."),
    ("university", "Which other universities did you apply to?",
     "Say it as it is, including rejections. Explain how you decided."),
    ("university", "What will you study in the first semester?",
     "Read your course plan again before the interview."),
    ("funding", "Who pays for your studies and living costs?",
     "Name the person or scholarship, their relationship to you, and the amount. It must match your bank documents."),
    ("funding", "What does your sponsor do for a living?",
     "Know their work and approximate income, and be ready to explain large recent deposits."),
    ("funding", "How much will your first year cost?",
     "Use your own numbers for tuition, rent, food and insurance. The budget planner can help you prepare them."),
    ("career", "What do you plan to do after graduating?",
     "Describe a realistic plan. It may still change, and you can say so."),
    ("career", "How will this degree help your career?",
     "Link skills from the course to a type of job."),
    ("accommodation", "Where will you live?",
     "Say what you have arranged, or which steps you have taken so far. Do not claim a booking you do not have."),
    ("accommodation", "Do you have family or friends in the country?",
     "Answer truthfully, including their status if you are asked."),
    ("return", "Do you plan to return home after your studies?",
     "State your real intention and the reasons for it. Rules for staying after graduation differ by country, so read the "
     "official page first."),
    ("return", "What ties do you have to your home country?",
     "Mention only what is true, for example family, property, a job offer or a business."),
)
