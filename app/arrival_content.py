"""General advice written by Globify for the Arrival & Student Life pages.

It is the same for every destination, so it states no law, price, phone number or service of any country. Pages show
it under "General advice from Globify", apart from the sourced records. Anything specific to a destination belongs in
an ArrivalGuide record with an official source."""

# topic -> ((heading, (line, ...)), ...)
ADVICE = {
    "official": (
        ("Before your first appointment", (
            "Find out which offices you must visit, in which order, and whether you need an appointment.",
            "Take originals and copies: passport, visa, admission letter, rental agreement and insurance.",
            "Keep every confirmation you are given. Banks, insurers and your university may ask for them.")),
    ),
    "airport": (
        ("Keep in your hand luggage", (
            "Passport, visa, admission letter, accommodation address and insurance papers.",
            "Medicines with their prescription, chargers, one change of clothes and some money in the local currency.",
            "The phone number and address of the place where you will sleep, also on paper.")),
        ("After landing", (
            "Follow the signs to passport control, then baggage collection, then customs.",
            "Answer the officer's questions simply and truthfully, and show the documents you are asked for.",
            "Report missing or damaged baggage at the airline's desk before you leave the baggage hall.",
            "Use official taxi ranks, ticket machines and transfer desks. Do not follow people who offer rides inside the "
            "terminal.")),
        ("If you miss a connection", (
            "Go to the airline's desk or call the number on your ticket first. Buy a new ticket only after that.",
            "Tell the person who is expecting you, and your accommodation if you will check in late.")),
    ),
    "accommodation": (
        ("Comparing options", (
            "Compare the full monthly cost: rent, heating, electricity, internet and any service fees.",
            "Check the journey to your campus at the time you would really travel.",
            "Read about the area, and ask current students or the university's housing office.")),
        ("Rental agreements and deposits", (
            "Read the whole agreement before you sign. Ask for a translation of anything you do not understand.",
            "Check the start and end date, notice period, what the rent includes and who pays for repairs.",
            "Ask how the deposit is protected and when it is returned. Keep the receipt.",
            "Take dated photos of the rooms on the day you move in.")),
        ("Warning signs of a scam", (
            "You are asked to pay before you have seen the place or signed anything.",
            "The price is far below similar places, or the photos appear in other adverts.",
            "The landlord is abroad, cannot show the place and offers to post the keys.",
            "You are pushed to decide today, or asked to pay by cash transfer, gift card or cryptocurrency.")),
        ("Check before you pay", (
            "See the place in person or on a live video call, and ask to see the actual room.",
            "Check who the landlord or agency is, independently of the advert.",
            "Send copies of your passport only to somebody you have checked.",
            "Your university's housing office can often tell you whether an offer looks normal.")),
    ),
    "transport": (
        ("Getting around", (
            "Plan your first journeys with the operator's own website or app.",
            "Before you buy a long ticket, check whether your university fee or student card already includes travel.",
            "Keep your ticket and student card with you. Inspectors can ask for both.",
            "Save the last departure home before you go out in the evening.")),
    ),
    "connectivity": (
        ("Before you travel", (
            "Check that your phone is not locked to your current network, and whether it supports eSIM.",
            "Keep your old number active until every bank and account has your new one.",
            "Download offline maps and the messages with your address.")),
        ("Choosing a plan", (
            "Compare the contract length, data, calls to your home country and the notice period on the provider's page.",
            "A prepaid plan is easier to leave than a long contract while you are still finding your way.",
            "Ask which documents the provider needs. Some want an ID or a local address.")),
    ),
    "banking": (
        ("Opening an account", (
            "Ask the bank which documents it needs and whether you can start before you arrive. Every bank decides for "
            "itself, and no account is guaranteed.",
            "Compare monthly fees, card fees and the cost of receiving money from abroad.",
            "Keep another way to pay for the first weeks, because an account can take time.")),
        ("Sending and changing money", (
            "Compare the exchange rate and the fee together, not only the fee.",
            "Check how long a transfer takes before rent or fees are due.")),
        ("Staying safe", (
            "Never give anyone your PIN, password or one-time code. A bank does not ask for them.",
            "Never receive or pass on money for somebody else. It can be money laundering, even if you did not know.",
            "Be careful with calls about your visa, taxes or a parcel that ask for a payment. Hang up and call the official "
            "number yourself.",
            "If your card is lost or you see a payment you do not know, contact your bank at once.")),
    ),
    "health": (
        ("Before you travel", (
            "Ask your insurer what is covered from the day you land, and carry the proof.",
            "Take enough of your regular medicine for the first weeks, in its original box with the prescription. Check "
            "that it is allowed in your destination.",
            "Bring your vaccination record and the names of your medicines.")),
        ("In the first weeks", (
            "Find out how to see a doctor before you need one, and register where that is required.",
            "Save the address of a pharmacy and a hospital near your home.")),
        ("Your wellbeing", (
            "Feeling homesick or tired in the first weeks is common. Sleep, regular meals and one fixed plan a week help.",
            "Talk to somebody early: a friend, your student advice service, a counsellor or a doctor.",
            "If you or somebody else is in danger, use the emergency number of the country you are in.")),
    ),
    "daily": (
        ("Food and shopping", (
            "Cook a few simple meals a week and compare a discount shop with the shop nearest to you.",
            "Look up opening hours. In some places shops close on Sundays and public holidays.",
            "Buy household items after you arrive. Ask first what your accommodation already has.")),
        ("Clothing and home", (
            "Look at the usual weather for your arrival month and the two months after it.",
            "Find out how laundry works in your building and what it costs.",
            "Ask your housemates about waste sorting, quiet hours and cleaning.")),
        ("Living with others", (
            "Being on time, queueing and greeting people matter in many places. Watch, and ask if you are unsure.",
            "Carry your student card. Ask about a student price before you pay.")),
    ),
    "work": (
        ("Before you accept a job", (
            "Check your own visa or permit first. It decides whether, how much and in which jobs you may work.",
            "If anything is unclear, ask your university's international office or the authority before you start.",
            "Never work more hours than your permission allows, and never without a contract or payslip. It can cost you "
            "your right to stay.")),
        ("Finding work", (
            "Start with your university's career service and its job board.",
            "Adapt your CV to what is usual locally, and keep it to facts you can prove.",
            "Prepare two or three short examples of what you have done, and ask a friend for a practice interview.",
            "An employer who asks you for money is not offering a real job.")),
        ("Studies come first", (
            "Do not plan your living costs around a job you do not have yet.",)),
    ),
    "community": (
        ("Meeting people", (
            "Go to orientation, even to the parts that look dull. It is where most people find their first friends.",
            "Pick one club or society and go three times before you decide.",
            "Follow the official pages of your university and its students' union for events.",
            "Volunteering and language exchanges are good ways to practise the language. Check first whether your visa "
            "allows voluntary work.")),
        ("Stay safe", (
            "Meet new contacts in public places first.",
            "Be careful with groups that ask for money, documents or bank details.")),
    ),
    "emergency": (
        ("In an emergency", (
            "Get to a safe place, then call the local emergency number.",
            "Say where you are, what happened, how many people are hurt, and your name. Stay on the line.",
            "If you do not speak the language, say the name of your language and ask for an interpreter.",
            "When it is over, tell your university and, if you need it, your embassy.")),
        ("If your passport is lost or stolen", (
            "Report it to the police and ask for a copy of the report.",
            "Contact your embassy or consulate about an emergency travel document or a new passport.",
            "Tell the immigration authority and your university if your visa or permit was in the passport.",
            "Copies of your passport and visa make every one of these steps faster.")),
        ("If you suddenly have nowhere to stay", (
            "Contact your university's housing or international office first, and its emergency contact outside office "
            "hours.",
            "Do not pay a stranger for a room you have not seen, even when it is urgent.")),
    ),
}

# Suggested tasks of Globify for every destination, loaded once as editable records (services/arrival_data.py).
# (list, group, title, detail, day after arrival or None, page it links to)
CHECKLIST = (
    ("before", "documents", "Passport", "Check the expiry date and that it has free pages.", -60, "visa"),
    ("before", "documents", "Student visa or entry permission", "Check the name, dates and conditions on it.", -30, "visa"),
    ("before", "documents", "University admission letter", "Print it and keep it in your hand luggage.", -30, "documents"),
    ("before", "documents", "Academic documents", "Certificates and transcripts, with certified translations if your "
     "university asked for them.", -30, "documents"),
    ("before", "documents", "Travel and health insurance", "Cover should start on the day you land.", -21, "health"),
    ("before", "documents", "Accommodation confirmation", "The address is often asked for at the border.", -21, "stays"),
    ("before", "documents", "Flight tickets", None, -21, "flights"),
    ("before", "documents", "Emergency contacts on paper", "Family, university and accommodation.", -7, "contacts"),
    ("before", "documents", "Digital copies of every document", "Store them where you can open them without your phone.",
     -7, "documents"),
    ("before", "travel", "Book your flight", "Check the date your university expects you first.", -45, "flights"),
    ("before", "travel", "Check your baggage allowance", "On the airline's own page, for every flight of the journey.", -14,
     "flights"),
    ("before", "travel", "Read the airport information", "Know the way from the airport to your first address.", -7, "flights"),
    ("before", "travel", "Arrange currency for the first days", "Check the rules for carrying cash across the border.", -7,
     "banking"),
    ("before", "travel", "Check that your cards work abroad", "Ask your bank about fees and limits, and tell it you are "
     "travelling.", -14, "banking"),
    ("before", "travel", "Save your emergency contact list in your phone", None, -7, "contacts"),
    ("before", "personal", "Medicines and prescriptions, if you need any", "Check that they are allowed in your destination.",
     -14, "health"),
    ("before", "personal", "Clothing for the climate", None, -10, "daily"),
    ("before", "personal", "Personal essentials", None, -5, None),
    ("before", "personal", "Electronic devices", None, -5, None),
    ("before", "personal", "Chargers and plug adapters", "Look up the plug type of your destination.", -5, None),
    ("before", "personal", "Write down important addresses and numbers", None, -5, "contacts"),
    ("arrival", None, "Reach your accommodation", None, 0, "stays"),
    ("arrival", None, "Confirm your check-in", "Get the keys, the house rules and a receipt.", 0, "stays"),
    ("arrival", None, "Tell your family you arrived", None, 0, "contacts"),
    ("arrival", None, "Learn the local emergency contacts", None, 1, "contacts"),
    ("arrival", None, "Buy immediate essentials", "Food, water and what you need for the first night.", 1, "daily"),
    ("setup", None, "Get a SIM card or eSIM", None, 2, "connectivity"),
    ("setup", None, "Learn your route to the university", "Try it once before your first class.", 3, "transport"),
    ("setup", None, "Complete your university registration", "Ask for your student card at the same time.", 5, "official"),
    ("setup", None, "Start opening a bank account", "Ask the bank which documents it needs.", 6, "banking"),
    ("setup", None, "Check your health insurance and how to see a doctor", None, 7, "health"),
    ("setup", None, "Check which local registrations apply to you", "For example your address or your residence permit.", 4,
     "official"),
    ("month", None, "Go to orientation", None, 5, "community"),
    ("month", None, "Explore your area", None, 9, "daily"),
    ("month", None, "Find your regular grocery shops", None, 10, "daily"),
    ("month", None, "Look at student societies and clubs", None, 11, "community"),
    ("month", None, "Finish open university tasks", "Course choice, library access and IT accounts.", 12, "official"),
    ("month", None, "Review your first expenses", None, 14, "budget"),
    ("month", None, "Set up a study routine", None, 17, None),
    ("month", None, "Find your pharmacy, post office and other local services", None, 19, "health"),
    ("month", None, "Look at career services and student opportunities", "Check your work rights first.", 22, "work"),
    ("month", None, "Review your monthly budget", None, 28, "budget"),
    ("month", None, "Go through everything still open", None, 30, None),
)
