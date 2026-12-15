"""Additional destinations for the development/demo catalogue (36 countries).

Descriptions are deliberately general. Official links are listed only where the government or national
study portal is well established; where none is listed, students are pointed to universities and the
national education authority. No costs, deadlines or visa rules are stated as facts.
"""

_COST = ("Tuition and living costs depend on the university, the city and your nationality. Use official "
         "university pages for fees and build your own estimate with the cost calculator.")
_APPLY = ("International applicants usually apply directly to each university. Check the program page for "
          "the application route, required documents and any entrance tests.")
_SCHOL = "Look for government, university and foundation scholarships, and check eligibility in each official call."
_VISA = " Most international students need a student visa or residence permit; check the official immigration website."


def country(name, slug, iso, region, languages, popular, description, links=None, featured=False,
            application_info=_APPLY, scholarship_info=_SCHOL, degree_levels="Bachelor, Master, PhD"):
    return dict(name=name, slug=slug, iso_code=iso, region=region, is_featured=featured, languages=languages,
                degree_levels=degree_levels, popular_fields=popular, description=description,
                average_cost_info=_COST, application_info=application_info + _VISA,
                scholarship_info=scholarship_info, official_links=links)


COUNTRIES = [
    # ---------------- Europe ----------------
    country("Spain", "spain", "ES", "Southern Europe", "Spanish, Catalan (in Catalonia), English (some programs)",
            "Business, Engineering, Architecture, Economics, Tourism",
            "Spain has large public universities, well-known technical universities and private business schools, "
            "with a growing number of master's programs taught in English."),
    country("Portugal", "portugal", "PT", "Southern Europe", "Portuguese, English (some master's programs)",
            "Engineering, Business, Architecture, Computer Science",
            "Portugal's public universities in Lisbon and Porto offer engineering, business and science programs, "
            "including master's programs taught in English.",
            links="Directorate-General for Higher Education|https://www.dges.gov.pt"),
    country("Switzerland", "switzerland", "CH", "Western Europe", "German, French, Italian, English (many master's)",
            "Engineering, Computer Science, Physics, Finance, Life Sciences",
            "Switzerland's federal institutes of technology and cantonal universities are research-intensive, with "
            "many master's programs taught in English.",
            links="swissuniversities|https://www.swissuniversities.ch\n"
                  "State Secretariat for Education, Research and Innovation|https://www.sbfi.admin.ch", featured=True),
    country("Denmark", "denmark", "DK", "Northern Europe", "Danish, English (many master's programs)",
            "Engineering, Life Sciences, Business, Design, Environmental Science",
            "Denmark's universities emphasise project work and research, and offer many English-taught master's programs.",
            links="Study in Denmark|https://studyindenmark.dk"),
    country("Norway", "norway", "NO", "Northern Europe", "Norwegian, English (many master's programs)",
            "Engineering, Environmental Science, Physics, Economics",
            "Norway's public universities offer research-led programs, with English-taught options mainly at "
            "master's and PhD level.",
            links="Study in Norway|https://www.studyinnorway.no"),
    country("Poland", "poland", "PL", "Central Europe", "Polish, English (many programs)",
            "Computer Science, Engineering, Medicine, Business",
            "Poland has large universities in Warsaw and Kraków and a wide choice of English-taught programs.",
            links="Polish National Agency for Academic Exchange (NAWA)|https://nawa.gov.pl"),
    country("Czech Republic", "czech-republic", "CZ", "Central Europe", "Czech, English (many programs)",
            "Computer Science, Engineering, Medicine, Economics",
            "Czech universities, many based in Prague, offer programs in Czech and a range of programs in English.",
            links="Study in the Czech Republic|https://www.studyin.cz"),
    country("Hungary", "hungary", "HU", "Central Europe", "Hungarian, English (many programs)",
            "Engineering, Computer Science, Medicine, Economics",
            "Hungary's universities in Budapest and other cities offer many English-taught programs, and the "
            "government runs an international scholarship program.",
            links="Study in Hungary|https://studyinhungary.hu"),
    country("Estonia", "estonia", "EE", "Northern Europe", "Estonian, English (many master's programs)",
            "Computer Science, Cybersecurity, Software Engineering, Business",
            "Estonia is known for digital public services, and its universities offer English-taught programs in "
            "technology and business.",
            links="Study in Estonia|https://www.studyinestonia.ee"),
    # ---------------- North America ----------------
    country("United States", "united-states", "US", "North America", "English",
            "Computer Science, Engineering, Business, Data Science, Economics, Public Health",
            "The United States has thousands of colleges and universities, from large public research universities "
            "to private institutions, with study usually combining majors and electives.",
            links="EducationUSA (U.S. Department of State)|https://educationusa.state.gov\n"
                  "Study in the States (Department of Homeland Security)|https://studyinthestates.dhs.gov",
            featured=True),
    country("Mexico", "mexico", "MX", "Latin America", "Spanish, English (some programs)",
            "Engineering, Business, Architecture, Economics",
            "Mexico has large public universities and private institutions, with most programs taught in Spanish.",
            links="Mexican Agency for International Development Cooperation (AMEXCID)|https://www.gob.mx/amexcid"),
    # ---------------- Latin America ----------------
    country("Brazil", "brazil", "BR", "Latin America", "Portuguese",
            "Engineering, Agriculture and Food Science, Medicine, Economics",
            "Brazil's public universities are strong in research, particularly in engineering, agriculture and the "
            "sciences. Programs are mostly taught in Portuguese."),
    country("Argentina", "argentina", "AR", "Latin America", "Spanish",
            "Engineering, Economics, Medicine, Law",
            "Argentina's public and private universities, many based in Buenos Aires, teach mainly in Spanish."),
    country("Chile", "chile", "CL", "Latin America", "Spanish",
            "Engineering, Economics, Business, Environmental Science",
            "Chile's leading universities in Santiago offer research-oriented programs, taught mainly in Spanish."),
    country("Colombia", "colombia", "CO", "Latin America", "Spanish",
            "Engineering, Business, Economics, Environmental Science",
            "Colombia has public and private universities, with Bogotá hosting several of the largest. Programs are "
            "mostly taught in Spanish."),
    # ---------------- Oceania ----------------
    country("New Zealand", "new-zealand", "NZ", "Oceania", "English",
            "Engineering, Environmental Science, Agriculture and Food Science, Business",
            "New Zealand's universities offer English-taught programs across the sciences, engineering and business.",
            links="Study with New Zealand|https://www.studywithnewzealand.govt.nz\n"
                  "Immigration New Zealand|https://www.immigration.govt.nz"),
    # ---------------- Asia ----------------
    country("Japan", "japan", "JP", "East Asia", "Japanese, English (some programs)",
            "Engineering, Computer Science, Robotics, Economics",
            "Japan's national and private universities offer programs in Japanese and a growing number of degree "
            "programs taught in English, especially at graduate level.",
            links="Study in Japan|https://www.studyinjapan.go.jp/en/\n"
                  "Japan Student Services Organization (JASSO)|https://www.jasso.go.jp/en/", featured=True),
    country("South Korea", "south-korea", "KR", "East Asia", "Korean, English (some programs)",
            "Engineering, Computer Science, Business, Electronics Engineering",
            "South Korea's universities are known for engineering and technology, and some offer programs taught in "
            "English.",
            links="Study in Korea|https://www.studyinkorea.go.kr"),
    country("China", "china", "CN", "East Asia", "Chinese, English (some programs)",
            "Engineering, Computer Science, Business, Medicine",
            "China's leading universities offer programs in Chinese and a range of programs in English for "
            "international students.",
            links="Campus China|https://www.campuschina.org"),
    country("Hong Kong SAR", "hong-kong", "HK", "East Asia", "English, Chinese",
            "Business, Finance, Engineering, Computer Science, Law",
            "Hong Kong's universities teach mainly in English and are known for business, engineering and the "
            "sciences.",
            links="Education Bureau|https://www.edb.gov.hk\nImmigration Department|https://www.immd.gov.hk"),
    country("Singapore", "singapore", "SG", "Southeast Asia", "English",
            "Computer Science, Engineering, Business, Finance",
            "Singapore's autonomous universities teach in English and are strong in engineering, computing and "
            "business.",
            links="Immigration & Checkpoints Authority (Student's Pass)|https://www.ica.gov.sg"),
    country("Malaysia", "malaysia", "MY", "Southeast Asia", "English, Malay",
            "Engineering, Business, Computer Science",
            "Malaysia's public and private universities, including branch campuses of foreign universities, offer "
            "many programs taught in English.",
            links="Education Malaysia Global Services|https://educationmalaysia.gov.my"),
    country("India", "india", "IN", "South Asia", "English, Hindi and regional languages",
            "Engineering, Computer Science, Management, Economics",
            "India has a very large higher-education system, including the Indian Institutes of Technology and "
            "Management and central universities, with teaching mainly in English.",
            links="Study in India|https://www.studyinindia.gov.in\n"
                  "Indian Council for Cultural Relations|https://www.iccr.gov.in"),
    country("Thailand", "thailand", "TH", "Southeast Asia", "Thai, English (international programs)",
            "Engineering, Business, Public Health, Hospitality and Tourism",
            "Thailand's leading universities run international programs taught in English alongside Thai-language "
            "programs."),
    # ---------------- Middle East ----------------
    country("United Arab Emirates", "united-arab-emirates", "AE", "Middle East", "English, Arabic",
            "Engineering, Business, Computer Science",
            "The UAE hosts national universities and international branch campuses, most teaching in English.",
            links="Ministry of Education|https://www.moe.gov.ae"),
    country("Qatar", "qatar", "QA", "Middle East", "English, Arabic",
            "Engineering, Business, Computer Science, Public Health",
            "Qatar's national university and the universities in Education City teach mainly in English."),
    country("Saudi Arabia", "saudi-arabia", "SA", "Middle East", "Arabic, English",
            "Engineering, Computer Science, Chemistry",
            "Saudi Arabia's research universities include graduate-only institutions teaching in English.",
            links="Ministry of Education|https://moe.gov.sa"),
    country("Israel", "israel", "IL", "Middle East", "Hebrew, English (some graduate programs)",
            "Computer Science, Engineering, Physics, Life Sciences",
            "Israel's research universities are known for science and technology. Most undergraduate programs are "
            "in Hebrew, with some graduate programs in English.",
            links="Council for Higher Education|https://che.org.il/en/"),
    country("Turkey", "turkey", "TR", "Europe and Middle East", "Turkish, English (many universities)",
            "Engineering, Business, Economics, Architecture",
            "Turkey has public and foundation universities; several teach many or all programs in English.",
            links="Türkiye Scholarships|https://www.turkiyeburslari.gov.tr\n"
                  "Council of Higher Education (YÖK)|https://www.yok.gov.tr"),
    # ---------------- Africa ----------------
    country("South Africa", "south-africa", "ZA", "Africa", "English",
            "Engineering, Business, Medicine, Environmental Science",
            "South Africa's research universities teach in English and offer programs across engineering, "
            "business, health and the sciences.",
            links="Department of Higher Education and Training|https://www.dhet.gov.za"),
    country("Egypt", "egypt", "EG", "Africa", "Arabic, English (some universities)",
            "Engineering, Business, Medicine, Architecture",
            "Egypt has large public universities teaching mainly in Arabic, and private universities teaching in "
            "English."),
    country("Ghana", "ghana", "GH", "Africa", "English",
            "Engineering, Business, Agriculture and Food Science, Public Health",
            "Ghana's public universities teach in English and offer programs in engineering, business, agriculture "
            "and health."),
    country("Kenya", "kenya", "KE", "Africa", "English, Swahili",
            "Business, Computer Science, Engineering, Public Health",
            "Kenya's public and private universities, many in Nairobi, teach in English."),
    country("Morocco", "morocco", "MA", "Africa", "Arabic, French, English (some universities)",
            "Engineering, Business, Agriculture and Food Science",
            "Morocco's universities teach mainly in French and Arabic, with some institutions teaching in English."),
    country("Rwanda", "rwanda", "RW", "Africa", "English, French, Kinyarwanda",
            "Engineering, Computer Science, Public Health",
            "Rwanda's higher-education sector includes the national university and international institutions in "
            "Kigali teaching in English."),
    country("Nigeria", "nigeria", "NG", "Africa", "English",
            "Engineering, Medicine, Law, Business",
            "Nigeria has one of Africa's largest university systems, with federal, state and private universities "
            "teaching in English."),
]
