"""FAQs and guide articles. General guidance only: no specific fees, deadlines or visa rules."""

FAQS = [
    # About the platform
    ("About Globify", "Is Globify free for students?",
     "Yes. Creating an account, building your profile and using the planning tools is free for students."),
    ("About Globify", "Can Globify guarantee admission or a scholarship?",
     "No. Universities, scholarship providers and immigration authorities make their own decisions. We help you "
     "research and prepare; we never promise outcomes."),
    ("About Globify", "Where does the information on Globify come from?",
     "Each record links to its official source and shows when it was last verified. Records marked \"Demo data - "
     "verify with official source\" are examples and must be checked before you rely on them."),
    ("About Globify", "How do I report information that looks wrong?",
     "Use the \"Report incorrect information\" link on any university, program, scholarship or country page, or "
     "send us a message through the contact form."),
    ("About Globify", "Who can see my documents?",
     "Your documents are private to you, your assigned expert and administrators who need access to support you."),
    # Planning
    ("Planning", "When should I start planning to study abroad?",
     "Many students start 12 to 18 months before their intended start date. That leaves time for research, "
     "language tests, documents and scholarship deadlines, which are often earlier than admission deadlines."),
    ("Planning", "How do I choose a country?",
     "Compare the language of instruction, the programs available in your field, total costs, post-study options "
     "and how you feel about living there. Our destination pages are a starting point."),
    ("Planning", "How many programs should I apply to?",
     "There is no fixed number. Many students apply to a balanced mix of programs that are a strong, reasonable "
     "and ambitious match for their profile, within what they can manage well."),
    ("Planning", "How do I estimate my costs?",
     "Collect tuition figures from official program pages and living costs from university housing pages and "
     "official sources, then add them up in our cost calculator. Treat the result as an estimate."),
    ("Planning", "Do I need to know the local language?",
     "Not always. Many master's programs are taught in English, but learning the local language helps with daily "
     "life, part-time work and careers."),
    # Applications
    ("Applications", "What documents do most applications ask for?",
     "Commonly a passport, transcripts, degree certificates, a CV, a statement of purpose, recommendation letters "
     "and a language test report. Each program lists its own requirements."),
    ("Applications", "What is a statement of purpose?",
     "A short essay explaining your academic background, why you want the program and what you plan to do "
     "afterwards. It should be specific to each program."),
    ("Applications", "Do I need certified translations?",
     "If your documents are not in a language the university accepts, you will usually need certified "
     "translations. Check the program's document instructions."),
    ("Applications", "Which English test should I take?",
     "Take a test that every program on your list accepts. Check each program page for accepted tests and minimum scores."),
    ("Applications", "Can I apply before I graduate?",
     "Many universities accept applications from final-year students and make a conditional offer. The program "
     "page explains what you must submit later."),
    # Scholarships and finance
    ("Scholarships", "When should I apply for scholarships?",
     "As early as possible. Scholarship deadlines are often several months before admission deadlines, and some "
     "require you to apply for admission first."),
    ("Scholarships", "Are there scholarships for international students?",
     "Yes. Governments, universities, foundations and the EU all offer funding. Eligibility often depends on "
     "nationality, field and academic record."),
    ("Scholarships", "What is proof of funds?",
     "Many visa and residence processes ask you to show you can cover your living costs. The required amount and "
     "accepted evidence are set by the official immigration authority."),
    # Experts
    ("Working with an expert", "What does an expert do?",
     "Experts review your profile and shortlist, give feedback on documents such as your CV and statement of "
     "purpose, and help you plan tasks and deadlines."),
    ("Working with an expert", "How do I book a session?",
     "Create an account, complete your profile and request an appointment from your dashboard. Your expert can "
     "accept or suggest another time."),
    ("Working with an expert", "Are experts immigration lawyers?",
     "No. Experts give general study guidance. For visa questions, always follow the official immigration website "
     "or a qualified advisor."),
    ("Working with an expert", "Can I change my expert?",
     "Yes. Send a request through the contact form and an administrator will review it."),
]


def _article(title, category, summary, body):
    return dict(title=title, category=category, summary=summary, body=body.strip())


ARTICLES = [
    _article("How to choose a study destination", "Country Guides",
             "A practical framework for comparing countries on programs, language, cost and life after graduation.", """
## Start with your field
List the programs that match your background and goals first. A country only makes sense if it has strong options in your subject.

## Compare what actually differs
- Language of instruction and of daily life
- Total cost: tuition plus living costs for the full program
- Program length, for example one-year or two-year master's degrees
- Post-study work options, as published by the official immigration authority
- Climate, city size and distance from home

## Use official sources
Country portals and university websites are the reference. Treat blogs and forums as opinions.

> Shortlist two or three countries before comparing individual programs in depth.
"""),
    _article("Studying in Italy: an overview", "Country Guides",
             "What to know about Italian universities, English-taught programs and the pre-enrolment process.", """
## The university landscape
Italy has large public universities, specialised technical universities (politecnici) and private institutions. Many master's programs, especially in engineering, economics and design, are taught in English.

## Applying
International applicants usually apply to the university first. Non-EU applicants living abroad then complete pre-enrolment through the national Universitaly portal, where required. Follow the steps shown on each university's admissions page.

## Costs and support
Public university fees are often linked to family income, and regional right-to-study (DSU) agencies offer income-based grants. Check the official pages for current rules.

> Requirements change every year. Always confirm on the university and Universitaly websites.
"""),
    _article("Studying in Germany: an overview", "Country Guides",
             "Research universities, universities of applied sciences and how applications typically work.", """
## Two main types of university
Research universities focus on theory and research. Universities of applied sciences (Fachhochschulen) are more practice-oriented with closer industry links.

## Applying
Some programs use uni-assist to pre-check international documents, while others accept direct applications. The program page states which route applies.

## Funding
The DAAD scholarship database is the best place to start searching for funding.
"""),
    _article("Writing a strong statement of purpose", "Application Guides",
             "How to structure a statement of purpose that is specific, honest and easy to read.", """
## What admissions teams look for
They want to know why this program, why now and what you will do with it. Evidence matters more than adjectives.

## A simple structure
1. Your motivation, grounded in a concrete experience
2. Your academic and professional preparation
3. Why this specific program and university
4. Your goals after graduating

## Common mistakes
- Using the same text for every program
- Repeating your CV line by line
- Generic claims without examples
- Ignoring the word limit

> Ask someone who knows you to read it and tell you what they remember afterwards.
"""),
    _article("Getting strong recommendation letters", "Application Guides",
             "Who to ask, when to ask and how to help your referees write specific letters.", """
## Choose referees who know your work
A detailed letter from someone who taught or supervised you beats a vague letter from a well-known name.

## Ask early
Give referees several weeks' notice and a clear list of deadlines and submission instructions.

## Make it easy
- Share your CV and statement of purpose
- Remind them of specific projects or results
- Tell them what each program values
"""),
    _article("Building an academic CV", "Documents",
             "A clean CV format for university applications and what to include.", """
## Keep it clear
Use a simple layout, reverse chronological order and consistent formatting. One to two pages is usual for master's applications.

## Sections to include
- Education, with grades if they are strong
- Projects and research
- Work experience and internships
- Skills, languages and test scores
- Awards and activities

## Tailor it
Move the most relevant experience higher for each program.
"""),
    _article("Preparing your documents checklist", "Documents",
             "The documents most applications ask for and how to get them ready in time.", """
## Common documents
- Passport valid for your whole stay
- Transcripts and degree certificates
- Certified translations, where required
- CV and statement of purpose
- Recommendation letters
- Language test report

## Plan for lead times
Official transcripts, translations and apostilles can take weeks. Start early and keep digital copies organised in one place.
"""),
    _article("How to find scholarships that fit you", "Scholarships",
             "Where to search, how to check eligibility quickly and how to plan several applications.", """
## Where to look
- Government programs in your destination country
- University scholarships listed on program pages
- EU programs such as Erasmus Mundus
- Foundations in your home country

## Check eligibility first
Nationality, field, degree level and work experience rules rule out many options quickly. Read the official call before investing time.

## Plan the timeline
Scholarship deadlines are often earlier than admission deadlines. Put them in your calendar the day you find them.
"""),
    _article("Understanding scholarship types", "Scholarships",
             "Merit, need-based, full and partial awards explained.", """
## Common types
- **Merit-based** awards consider academic results and achievements
- **Need-based** grants consider family income or assets
- **Full scholarships** may cover tuition and living costs
- **Partial scholarships** or tuition waivers reduce costs

Always check what a scholarship covers and any conditions, such as minimum grades to keep it.
"""),
    _article("Student visa basics", "Visa Information",
             "The general steps of a student visa process and where to find reliable information.", """
## Rules come from official sources
Visa and residence rules depend on your nationality and destination, and they change. Only the official immigration website and the embassy or consulate are authoritative.

## Typical steps
1. Receive an admission letter
2. Check the official document list for your case
3. Book an appointment if one is required
4. Prepare proof of funds, insurance and accommodation, as requested
5. Submit the application and track it

> This guide is general information, not immigration advice.
"""),
    _article("Choosing an English test", "English Tests",
             "How to compare common English tests and plan when to take one.", """
## Check acceptance first
Look up the accepted tests and minimum scores on every program on your shortlist. Choose a test they all accept.

## Plan your date
Leave time for a retake before your earliest deadline, and check how long results take to arrive.

## Prepare with the official materials
Practice tests from the test provider show the real format and timing.
"""),
    _article("Budgeting for a year abroad", "Finance",
             "How to build a realistic budget from official figures.", """
## Separate the cost types
- Yearly costs such as tuition and insurance
- Monthly costs such as rent, food and transport
- One-off costs such as visa fees, travel and deposits

## Use real figures
Take tuition from the official program page and rent from university housing offices or local listings. Our cost calculator adds them up for you.

## Keep a buffer
Prices change and first months are expensive. Plan some margin for unexpected costs.
"""),
    _article("Finding accommodation as an international student", "Student Life",
             "Where to search for housing and how to avoid common scams.", """
## Where to start
University housing offices are the safest first stop. Many also list trusted private providers.

## Avoid scams
- Never pay before seeing a contract
- Be wary of prices far below the market
- Use traceable payment methods

## Timing
In popular cities, start searching as soon as you have an offer.
"""),
    _article("Settling in during your first weeks", "Student Life",
             "A checklist for arrival: registration, banking, health and building a routine.", """
## First steps
- Complete any arrival registration required locally
- Open a bank account if you need one
- Register with the health system or check your insurance
- Get a local phone number

## Build a support network
Join orientation events, student associations and language exchanges early.
"""),
    _article("Planning your career while you study", "Career",
             "How to use your years abroad to build experience and a professional network.", """
## Start early
Visit the career service in your first term and learn what support it offers.

## Build experience
Internships, research assistant roles and project work all strengthen your CV. Check what work rules apply to your permit on official sites.

## Network deliberately
Attend industry events, talk to alumni and keep your professional profile up to date.
"""),
    _article("How to compare programs objectively", "Application Guides",
             "Criteria to compare programs side by side without relying on rankings alone.", """
## Look beyond the name
- Curriculum and elective choices
- Teaching language and program length
- Total cost and funding options
- Admission requirements and your fit
- Location and cost of living
- Internship or thesis-with-industry options

Rankings measure specific things. Decide what matters to you, then compare programs on those points.
"""),
]
