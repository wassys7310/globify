"""Nationalities students can choose in the Visa Center: ISO 3166-1 code, country, nationality, other spellings.

Reference data only. It says nothing about visas: requirements exist for a nationality once an administrator (or
seed_data/visa_information.py) adds a nationality route."""

_LINES = """
AF|Afghanistan|Afghan
AL|Albania|Albanian
DZ|Algeria|Algerian
AD|Andorra|Andorran
AO|Angola|Angolan
AG|Antigua and Barbuda|Antiguan or Barbudan|Antiguan, Barbudan
AR|Argentina|Argentine|Argentinian, Argentinean
AM|Armenia|Armenian
AU|Australia|Australian
AT|Austria|Austrian
AZ|Azerbaijan|Azerbaijani
BS|Bahamas|Bahamian|The Bahamas
BH|Bahrain|Bahraini
BD|Bangladesh|Bangladeshi
BB|Barbados|Barbadian
BY|Belarus|Belarusian
BE|Belgium|Belgian
BZ|Belize|Belizean
BJ|Benin|Beninese
BT|Bhutan|Bhutanese
BO|Bolivia|Bolivian
BA|Bosnia and Herzegovina|Bosnian or Herzegovinian|Bosnian, Herzegovinian
BW|Botswana|Botswanan|Motswana, Batswana
BR|Brazil|Brazilian
BN|Brunei|Bruneian
BG|Bulgaria|Bulgarian
BF|Burkina Faso|Burkinabe|Burkinabé
BI|Burundi|Burundian
KH|Cambodia|Cambodian
CM|Cameroon|Cameroonian
CA|Canada|Canadian
CV|Cape Verde|Cape Verdean|Cabo Verde, Cabo Verdean
CF|Central African Republic|Central African
TD|Chad|Chadian
CL|Chile|Chilean
CN|China|Chinese|People's Republic of China
CO|Colombia|Colombian
KM|Comoros|Comorian
CG|Congo|Congolese (Congo)|Republic of the Congo
CD|DR Congo|Congolese (DR Congo)|Democratic Republic of the Congo, DRC
CR|Costa Rica|Costa Rican
CI|Côte d'Ivoire|Ivorian|Ivory Coast, Cote d'Ivoire
HR|Croatia|Croatian
CU|Cuba|Cuban
CY|Cyprus|Cypriot
CZ|Czechia|Czech|Czech Republic
DK|Denmark|Danish
DJ|Djibouti|Djiboutian
DM|Dominica|Dominican (Dominica)
DO|Dominican Republic|Dominican (Dominican Republic)
EC|Ecuador|Ecuadorian|Ecuadorean
EG|Egypt|Egyptian
SV|El Salvador|Salvadoran|Salvadorean
GQ|Equatorial Guinea|Equatorial Guinean
ER|Eritrea|Eritrean
EE|Estonia|Estonian
SZ|Eswatini|Swazi|Swaziland
ET|Ethiopia|Ethiopian
FJ|Fiji|Fijian
FI|Finland|Finnish
FR|France|French
GA|Gabon|Gabonese
GM|Gambia|Gambian|The Gambia
GE|Georgia|Georgian
DE|Germany|German
GH|Ghana|Ghanaian
GR|Greece|Greek
GD|Grenada|Grenadian
GT|Guatemala|Guatemalan
GN|Guinea|Guinean
GW|Guinea-Bissau|Bissau-Guinean
GY|Guyana|Guyanese
HT|Haiti|Haitian
HN|Honduras|Honduran
HK|Hong Kong|Hong Kong|Hong Konger
HU|Hungary|Hungarian
IS|Iceland|Icelandic
IN|India|Indian|Bharat
ID|Indonesia|Indonesian
IR|Iran|Iranian
IQ|Iraq|Iraqi
IE|Ireland|Irish
IL|Israel|Israeli
IT|Italy|Italian
JM|Jamaica|Jamaican
JP|Japan|Japanese
JO|Jordan|Jordanian
KZ|Kazakhstan|Kazakh|Kazakhstani
KE|Kenya|Kenyan
KI|Kiribati|I-Kiribati
XK|Kosovo|Kosovar|Kosovan
KW|Kuwait|Kuwaiti
KG|Kyrgyzstan|Kyrgyz
LA|Laos|Lao|Laotian
LV|Latvia|Latvian
LB|Lebanon|Lebanese
LS|Lesotho|Basotho|Mosotho
LR|Liberia|Liberian
LY|Libya|Libyan
LI|Liechtenstein|Liechtensteiner
LT|Lithuania|Lithuanian
LU|Luxembourg|Luxembourgish|Luxembourger
MO|Macao|Macanese|Macau
MG|Madagascar|Malagasy
MW|Malawi|Malawian
MY|Malaysia|Malaysian
MV|Maldives|Maldivian
ML|Mali|Malian
MT|Malta|Maltese
MH|Marshall Islands|Marshallese
MR|Mauritania|Mauritanian
MU|Mauritius|Mauritian
MX|Mexico|Mexican
FM|Micronesia|Micronesian
MD|Moldova|Moldovan
MC|Monaco|Monégasque|Monegasque, Monacan
MN|Mongolia|Mongolian
ME|Montenegro|Montenegrin
MA|Morocco|Moroccan
MZ|Mozambique|Mozambican
MM|Myanmar|Burmese|Burma
NA|Namibia|Namibian
NR|Nauru|Nauruan
NP|Nepal|Nepalese|Nepali
NL|Netherlands|Dutch|The Netherlands, Holland
NZ|New Zealand|New Zealander|Kiwi
NI|Nicaragua|Nicaraguan
NE|Niger|Nigerien
NG|Nigeria|Nigerian
KP|North Korea|North Korean
MK|North Macedonia|Macedonian
NO|Norway|Norwegian
OM|Oman|Omani
PK|Pakistan|Pakistani
PW|Palau|Palauan
PS|Palestine|Palestinian
PA|Panama|Panamanian
PG|Papua New Guinea|Papua New Guinean
PY|Paraguay|Paraguayan
PE|Peru|Peruvian
PH|Philippines|Filipino|Filipina, Philippine
PL|Poland|Polish
PT|Portugal|Portuguese
QA|Qatar|Qatari
RO|Romania|Romanian
RU|Russia|Russian|Russian Federation
RW|Rwanda|Rwandan
KN|Saint Kitts and Nevis|Kittitian or Nevisian|Kittitian, Nevisian
LC|Saint Lucia|Saint Lucian
VC|Saint Vincent and the Grenadines|Vincentian
WS|Samoa|Samoan
SM|San Marino|Sammarinese
ST|São Tomé and Príncipe|São Toméan|Sao Tomean, Sao Tome and Principe
SA|Saudi Arabia|Saudi|Saudi Arabian
SN|Senegal|Senegalese
RS|Serbia|Serbian
SC|Seychelles|Seychellois
SL|Sierra Leone|Sierra Leonean
SG|Singapore|Singaporean
SK|Slovakia|Slovak
SI|Slovenia|Slovenian|Slovene
SB|Solomon Islands|Solomon Islander
SO|Somalia|Somali
ZA|South Africa|South African
KR|South Korea|South Korean|Korean, Republic of Korea
SS|South Sudan|South Sudanese
ES|Spain|Spanish
LK|Sri Lanka|Sri Lankan
SD|Sudan|Sudanese
SR|Suriname|Surinamese
SE|Sweden|Swedish
CH|Switzerland|Swiss
SY|Syria|Syrian
TW|Taiwan|Taiwanese
TJ|Tajikistan|Tajik|Tajikistani
TZ|Tanzania|Tanzanian
TH|Thailand|Thai
TL|Timor-Leste|Timorese|East Timor, East Timorese
TG|Togo|Togolese
TO|Tonga|Tongan
TT|Trinidad and Tobago|Trinidadian or Tobagonian|Trinidadian, Tobagonian
TN|Tunisia|Tunisian
TR|Türkiye|Turkish|Turkey
TM|Turkmenistan|Turkmen
TV|Tuvalu|Tuvaluan
UG|Uganda|Ugandan
UA|Ukraine|Ukrainian
AE|United Arab Emirates|Emirati|UAE
GB|United Kingdom|British|UK, Great Britain
US|United States|American|USA, United States of America
UY|Uruguay|Uruguayan
UZ|Uzbekistan|Uzbek|Uzbekistani
VU|Vanuatu|Ni-Vanuatu|Vanuatuan
VA|Vatican City|Vatican|Holy See
VE|Venezuela|Venezuelan
VN|Vietnam|Vietnamese
YE|Yemen|Yemeni
ZM|Zambia|Zambian
ZW|Zimbabwe|Zimbabwean
"""

# [(iso_code, country_name, demonym, aliases or None)]
NATIONALITIES = [tuple((line.split("|") + [None])[:4]) for line in _LINES.strip().splitlines()]
