"""32 universities across the 12 destinations.

Tuple: (country slug, name, short name, city, official website, study areas, degree levels, featured, description)
"""
ALL = "Bachelor, Master, PhD"

UNIVERSITIES = [
    # Italy
    ("italy", "Politecnico di Milano", "PoliMi", "Milan", "https://www.polimi.it",
     "Engineering, Architecture, Design, Computer Science", ALL, True,
     "Italy's largest technical university, covering engineering, architecture and design, with many master's programs taught in English."),
    ("italy", "University of Bologna", "UniBo", "Bologna", "https://www.unibo.it",
     "Economics, Law, Humanities, Engineering, Medicine", ALL, True,
     "One of Europe's oldest universities, with campuses across Emilia-Romagna and a broad range of international programs."),
    ("italy", "Sapienza University of Rome", "Sapienza", "Rome", "https://www.uniroma1.it",
     "Engineering, Medicine, Physics, Humanities, Architecture", ALL, False,
     "A large public university in Rome offering programs across sciences, engineering, medicine and the humanities."),
    ("italy", "Politecnico di Torino", "PoliTo", "Turin", "https://www.polito.it",
     "Engineering, Architecture, Automotive Engineering, Computer Science", ALL, False,
     "A technical university in Turin known for engineering and architecture, with close links to the automotive and aerospace industries."),
    ("italy", "University of Padua", "UniPD", "Padua", "https://www.unipd.it",
     "Medicine, Engineering, Psychology, Physics, Data Science", ALL, False,
     "A historic research university in the Veneto region with a growing catalogue of English-taught programs."),
    # Germany
    ("germany", "Technical University of Munich", "TUM", "Munich", "https://www.tum.de",
     "Engineering, Computer Science, Natural Sciences, Management", ALL, True,
     "A research-focused technical university in Bavaria covering engineering, natural sciences, life sciences and management."),
    ("germany", "RWTH Aachen University", "RWTH", "Aachen", "https://www.rwth-aachen.de",
     "Mechanical Engineering, Electrical Engineering, Computer Science, Materials Science", ALL, False,
     "One of Germany's largest technical universities, known for mechanical and electrical engineering and industry partnerships."),
    ("germany", "Heidelberg University", "Heidelberg", "Heidelberg", "https://www.uni-heidelberg.de",
     "Medicine, Life Sciences, Physics, Humanities", ALL, False,
     "Germany's oldest university, with strong research in medicine, life sciences and physics."),
    ("germany", "Technische Universität Berlin", "TU Berlin", "Berlin", "https://www.tu.berlin",
     "Engineering, Computer Science, Urban Planning, Economics", ALL, False,
     "A technical university in the capital offering engineering, computing and planning programs."),
    # France
    ("france", "Sorbonne University", "Sorbonne", "Paris", "https://www.sorbonne-universite.fr",
     "Humanities, Natural Sciences, Medicine, Engineering", ALL, True,
     "A multidisciplinary research university in central Paris spanning humanities, sciences and medicine."),
    ("france", "Université Paris-Saclay", "Paris-Saclay", "Gif-sur-Yvette", "https://www.universite-paris-saclay.fr",
     "Mathematics, Physics, Computer Science, Life Sciences, Engineering", ALL, False,
     "A research-intensive university south of Paris with strengths in mathematics, physics and engineering."),
    ("france", "Université Grenoble Alpes", "UGA", "Grenoble", "https://www.univ-grenoble-alpes.fr",
     "Engineering, Physics, Environmental Science, Computer Science", ALL, False,
     "A university in the French Alps with strong science, engineering and environmental research."),
    # Netherlands
    ("netherlands", "Delft University of Technology", "TU Delft", "Delft", "https://www.tudelft.nl",
     "Engineering, Architecture, Computer Science, Applied Sciences", ALL, True,
     "The largest technical university in the Netherlands, with English-taught master's programs across engineering and design."),
    ("netherlands", "University of Amsterdam", "UvA", "Amsterdam", "https://www.uva.nl",
     "Social Sciences, Business, Data Science, Humanities, Law", ALL, False,
     "A large research university in Amsterdam offering many English-taught programs in social sciences, business and data."),
    ("netherlands", "Eindhoven University of Technology", "TU/e", "Eindhoven", "https://www.tue.nl",
     "Electrical Engineering, Computer Science, Industrial Design, Data Science", ALL, False,
     "A technical university in the Brainport region with close ties to high-tech industry."),
    # Sweden
    ("sweden", "KTH Royal Institute of Technology", "KTH", "Stockholm", "https://www.kth.se",
     "Engineering, Computer Science, Architecture, Sustainability", ALL, True,
     "Sweden's largest technical university, offering English-taught master's programs in engineering and technology."),
    ("sweden", "Lund University", "Lund", "Lund", "https://www.lunduniversity.lu.se",
     "Engineering, Economics, Social Sciences, Life Sciences", ALL, False,
     "A broad research university in southern Sweden with many international master's programs."),
    ("sweden", "Chalmers University of Technology", "Chalmers", "Gothenburg", "https://www.chalmers.se",
     "Engineering, Computer Science, Architecture, Maritime Studies", "Bachelor, Master, PhD", False,
     "A technical university in Gothenburg focused on engineering, technology and sustainability."),
    # Finland
    ("finland", "University of Helsinki", "UH", "Helsinki", "https://www.helsinki.fi",
     "Computer Science, Life Sciences, Education, Social Sciences", ALL, False,
     "Finland's largest university, offering international master's programs across sciences and humanities."),
    ("finland", "Aalto University", "Aalto", "Espoo", "https://www.aalto.fi",
     "Engineering, Business, Art and Design, Computer Science", ALL, True,
     "A multidisciplinary university combining technology, business, and art and design."),
    # United Kingdom
    ("united-kingdom", "University of Edinburgh", "Edinburgh", "Edinburgh", "https://www.ed.ac.uk",
     "Informatics, Medicine, Humanities, Engineering, Business", ALL, True,
     "A research university in Scotland's capital with a large informatics school and a broad postgraduate offer."),
    ("united-kingdom", "University of Manchester", "Manchester", "Manchester", "https://www.manchester.ac.uk",
     "Engineering, Business, Computer Science, Life Sciences", ALL, False,
     "A large research university in north-west England with many one-year taught master's programs."),
    # Ireland
    ("ireland", "Trinity College Dublin", "TCD", "Dublin", "https://www.tcd.ie",
     "Computer Science, Humanities, Business, Engineering, Medicine", ALL, True,
     "Ireland's oldest university, located in central Dublin, with strong computer science and humanities programs."),
    ("ireland", "University College Dublin", "UCD", "Dublin", "https://www.ucd.ie",
     "Business, Data Analytics, Engineering, Agriculture, Law", ALL, False,
     "Ireland's largest university, with a wide choice of postgraduate programs and a campus south of the city."),
    # Canada
    ("canada", "University of Toronto", "UofT", "Toronto", "https://www.utoronto.ca",
     "Computer Science, Engineering, Medicine, Business, Social Sciences", ALL, True,
     "A large public research university with three campuses in the Greater Toronto Area."),
    ("canada", "University of British Columbia", "UBC", "Vancouver", "https://www.ubc.ca",
     "Forestry, Engineering, Computer Science, Business, Life Sciences", ALL, False,
     "A research university with campuses in Vancouver and Kelowna."),
    # Australia
    ("australia", "University of Melbourne", "UniMelb", "Melbourne", "https://www.unimelb.edu.au",
     "Engineering, Business, Health Sciences, Law, Education", ALL, True,
     "A research university in central Melbourne with a graduate-focused degree structure."),
    ("australia", "University of Sydney", "USyd", "Sydney", "https://www.sydney.edu.au",
     "Engineering, Medicine, Business, Architecture, Data Science", ALL, False,
     "Australia's first university, offering coursework and research degrees across disciplines."),
    # Austria
    ("austria", "TU Wien", "TU Wien", "Vienna", "https://www.tuwien.at",
     "Engineering, Computer Science, Architecture, Physics", ALL, False,
     "A technical university in Vienna covering engineering, informatics, architecture and natural sciences."),
    ("austria", "University of Vienna", "Univie", "Vienna", "https://www.univie.ac.at",
     "Humanities, Social Sciences, Natural Sciences, Economics", ALL, False,
     "One of the largest universities in the German-speaking world, with a broad range of programs."),
    # Belgium
    ("belgium", "KU Leuven", "KU Leuven", "Leuven", "https://www.kuleuven.be",
     "Engineering, Economics, Bioscience, Medicine, Theology", ALL, True,
     "A research university in Flanders offering many English-taught master's programs."),
    ("belgium", "Ghent University", "UGent", "Ghent", "https://www.ugent.be",
     "Bioscience Engineering, Veterinary Medicine, Engineering, Economics", ALL, False,
     "A large Flemish university with strengths in bioscience engineering and life sciences."),
]

TUITION_INFO = ("Tuition depends on the program and on your applicant group (for example domestic or international "
                "students, or EU/EEA and non-EU students in Europe). "
                "Check the official website for current fees.")
REQUIREMENTS = ("Typically a completed prior degree in a related field, transcripts, a CV and a motivation letter. "
                "Some programs also ask for recommendation letters, test scores or a portfolio.")
ENGLISH = "English-taught programs require proof of English proficiency. Accepted tests and minimum scores are listed per program."
DEADLINES = "Deadlines vary by program, intake and applicant group. Check the official admissions calendar."
