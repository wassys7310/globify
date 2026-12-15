"""12 destination countries. Official links point to government or national study portals."""

_COST = ("Tuition and living costs depend on the university, the city and whether you are an EU/EEA "
         "applicant. Use official university pages for fees and build your own estimate.")

COUNTRIES = [
    dict(name="Italy", slug="italy", iso_code="IT", region="Southern Europe", is_featured=True,
         languages="Italian, English (many master's programs)", degree_levels="Bachelor, Master, PhD",
         popular_fields="Engineering, Architecture, Design, Economics, Computer Science, Fashion",
         description="Italy combines historic universities with strong technical and design schools. A growing "
                     "number of master's programs are taught in English, and public universities are generally "
                     "known for comparatively moderate tuition, often linked to family income.",
         average_cost_info=_COST + " Regional right-to-study agencies may offer income-based support.",
         application_info="International applicants usually apply to the university first and then complete "
                          "pre-enrolment through the national Universitaly portal, where required.",
         scholarship_info="Options include regional right-to-study (DSU) grants, university merit awards and "
                          "government programs for international students.",
         official_links="Universitaly (national portal)|https://www.universitaly.it\n"
                        "Ministry of University and Research|https://www.mur.gov.it/en"),
    dict(name="Germany", slug="germany", iso_code="DE", region="Western Europe", is_featured=True,
         languages="German, English (many master's programs)", degree_levels="Bachelor, Master, PhD",
         popular_fields="Mechanical Engineering, Computer Science, Automotive Engineering, Physics, Data Science",
         description="Germany is known for research-driven universities and universities of applied sciences with "
                     "close ties to industry. Many graduate programs are offered in English.",
         average_cost_info=_COST + " Semester contributions and tuition rules differ between federal states.",
         application_info="Some programs use the uni-assist service to pre-check international documents; "
                          "others accept applications directly. Each program page states which route applies.",
         scholarship_info="The DAAD scholarship database lists government, foundation and university funding.",
         official_links="DAAD - Study in Germany|https://www.daad.de/en/\n"
                        "Make it in Germany|https://www.make-it-in-germany.com/en/"),
    dict(name="France", slug="france", iso_code="FR", region="Western Europe", is_featured=True,
         languages="French, English (selected programs)", degree_levels="Bachelor, Master, PhD",
         popular_fields="Business, Engineering, Mathematics, Arts, International Relations",
         description="France offers public universities, specialist grandes écoles and business schools, with an "
                     "expanding range of programs taught in English.",
         average_cost_info=_COST,
         application_info="Students from many countries apply through the Campus France 'Études en France' "
                          "procedure. Check whether it applies to your nationality.",
         scholarship_info="Government programs such as Eiffel sit alongside university and regional awards.",
         official_links="Campus France|https://www.campusfrance.org/en"),
    dict(name="Netherlands", slug="netherlands", iso_code="NL", region="Western Europe", is_featured=True,
         languages="Dutch, English (widely used in higher education)", degree_levels="Bachelor, Master, PhD",
         popular_fields="Engineering, Business, Data Science, Psychology, Agriculture",
         description="Dutch universities are known for small-group teaching and a very large number of "
                     "English-taught programs, both at research universities and universities of applied sciences.",
         average_cost_info=_COST,
         application_info="Many programs use the national Studielink system alongside the university's own portal.",
         scholarship_info="Funding includes the NL Scholarship and university-specific excellence awards.",
         official_links="Study in NL|https://www.studyinnl.org\nStudielink|https://www.studielink.nl"),
    dict(name="Sweden", slug="sweden", iso_code="SE", region="Northern Europe", is_featured=True,
         languages="Swedish, English (most master's programs)", degree_levels="Bachelor, Master, PhD",
         popular_fields="Engineering, Sustainability, Computer Science, Design, Life Sciences",
         description="Swedish universities emphasise independent study, group work and sustainability, with most "
                     "master's programs taught in English.",
         average_cost_info=_COST,
         application_info="Most programs use the national University Admissions in Sweden portal, which has "
                          "fixed application rounds.",
         scholarship_info="The Swedish Institute and individual universities offer scholarships for some nationalities.",
         official_links="Study in Sweden|https://studyinsweden.se\n"
                        "University Admissions in Sweden|https://www.universityadmissions.se"),
    dict(name="Finland", slug="finland", iso_code="FI", region="Northern Europe", is_featured=True,
         languages="Finnish, Swedish, English (many master's programs)", degree_levels="Bachelor, Master, PhD",
         popular_fields="Computer Science, Education, Engineering, Design, Environmental Science",
         description="Finland has research universities and universities of applied sciences with a strong focus "
                     "on technology, education and innovation.",
         average_cost_info=_COST,
         application_info="Many programs are applied to through the national Studyinfo service during joint "
                          "application periods.",
         scholarship_info="Universities run their own scholarship schemes, and some government programs exist for doctoral study.",
         official_links="Study in Finland|https://www.studyinfinland.fi\nStudyinfo|https://opintopolku.fi"),
    dict(name="United Kingdom", slug="united-kingdom", iso_code="GB", region="Western Europe", is_featured=True,
         languages="English", degree_levels="Bachelor, Master, PhD",
         popular_fields="Business, Law, Medicine, Engineering, Humanities, Computer Science",
         description="UK universities offer many one-year taught master's degrees and a long research tradition.",
         average_cost_info=_COST,
         application_info="Undergraduate applications go through UCAS; postgraduate applications usually go "
                          "directly to each university.",
         scholarship_info="Government programs such as Chevening and Commonwealth sit alongside university awards.",
         official_links="Study UK (British Council)|https://study-uk.britishcouncil.org\n"
                        "UK Student visa (GOV.UK)|https://www.gov.uk/student-visa"),
    dict(name="Ireland", slug="ireland", iso_code="IE", region="Western Europe", is_featured=True,
         languages="English, Irish", degree_levels="Bachelor, Master, PhD",
         popular_fields="Computer Science, Pharmaceutical Science, Business, Data Analytics, Engineering",
         description="Ireland's English-speaking universities have close links with the technology and life-sciences sectors.",
         average_cost_info=_COST,
         application_info="Postgraduate applications usually go directly to universities; undergraduates from "
                          "the EU often apply through the CAO.",
         scholarship_info="The Government of Ireland International Education Scholarships and university awards are available.",
         official_links="Education in Ireland|https://www.educationinireland.com\n"
                        "Irish Immigration Service|https://www.irishimmigration.ie"),
    dict(name="Canada", slug="canada", iso_code="CA", region="North America",
         languages="English, French", degree_levels="Bachelor, Master, PhD",
         popular_fields="Computer Science, Business, Engineering, Health Sciences, Environmental Studies",
         description="Canadian universities and colleges offer research-intensive and career-focused programs in "
                     "English and French.",
         average_cost_info=_COST,
         application_info="Applications go to each institution; study permit rules are set by the federal government.",
         scholarship_info="Government and university scholarships exist, many aimed at graduate researchers.",
         official_links="Study in Canada (IRCC)|https://www.canada.ca/en/immigration-refugees-citizenship/services/study-canada.html\n"
                        "EduCanada|https://www.educanada.ca"),
    dict(name="Australia", slug="australia", iso_code="AU", region="Oceania",
         languages="English", degree_levels="Bachelor, Master, PhD",
         popular_fields="Engineering, Business, Health, Environmental Science, Information Technology",
         description="Australian universities offer a wide range of coursework and research degrees and several "
                     "intakes each year.",
         average_cost_info=_COST,
         application_info="Apply to each university directly or through an authorised representative. Visa rules "
                          "are published by the Department of Home Affairs.",
         scholarship_info="Australia Awards and university scholarships are available for some applicants.",
         official_links="Study Australia|https://www.studyaustralia.gov.au\n"
                        "Department of Home Affairs|https://immi.homeaffairs.gov.au"),
    dict(name="Austria", slug="austria", iso_code="AT", region="Central Europe",
         languages="German, English (selected master's programs)", degree_levels="Bachelor, Master, PhD",
         popular_fields="Engineering, Music, Economics, Life Sciences, Computer Science",
         description="Austria's public universities are strong in technical subjects, economics and the arts.",
         average_cost_info=_COST,
         application_info="Applications go to each university, often with an online pre-registration step.",
         scholarship_info="The OeAD scholarship database lists national and university funding.",
         official_links="Study in Austria|https://studyinaustria.at\nOeAD|https://oead.at/en/"),
    dict(name="Belgium", slug="belgium", iso_code="BE", region="Western Europe",
         languages="Dutch, French, German, English (many master's programs)", degree_levels="Bachelor, Master, PhD",
         popular_fields="Engineering, Economics, Bioscience, European Studies, Medicine",
         description="Belgium's universities are split between the Flemish and French-speaking communities and "
                     "host many international and European studies programs.",
         average_cost_info=_COST,
         application_info="Applications go directly to each university; rules differ between the Flemish and "
                          "French-speaking communities.",
         scholarship_info="University awards and regional programs are available, such as Master Mind in Flanders.",
         official_links="Study in Flanders|https://www.studyinflanders.be\nStudy in Belgium|https://www.studyinbelgium.be"),
]
