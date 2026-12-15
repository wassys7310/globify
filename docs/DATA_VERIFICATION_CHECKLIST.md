# Data Verification Checklist (for administrators)

Globify shows information that students use for real decisions: where to apply, what it costs, when to
apply and which visa documents to bring. **Nothing in the current database has been verified against an
official source.** This checklist lists what must be checked before real students rely on it, and how.

## Current state (counted on 13 Dec 2026 from a copy of `instance\globify.db`)

| Data | Records | With official URL | Verified (`last_verified` set) | Notes |
|---|---:|---:|---:|---|
| Countries | 48 | 35 | 0 | 13 countries have no official source link |
| Universities | 220 | 220 | 0 | real universities and websites; all flagged demo |
| Programs | 959 | 959 | 0 | **generated** from each university's known subjects. Titles, duration, intake and language are typical values for the country, **not checked per program**. No tuition recorded |
| Scholarships | 113 | 113 | 0 | all flagged demo |
| Program / university / scholarship deadlines | 0 | – | – | no official deadlines recorded at all |
| Admission and scholarship requirements | 0 | – | – | none recorded |
| Cost-of-living figures | 10 | 10 | 0 | "Not yet verified" |
| Visa categories, routes, rules, document and financial rules | 75 | 75 | 0 | "Awaiting verification"; German embassy sites could not be read automatically |
| Arrival guides, checklist items, airports | 108 | 65 | 0 | "Awaiting verification"; emergency numbers stay hidden until verified |
| Exchange rates | 29 | ECB feed | automatic | refreshed by `flask update-rates` |

All catalogue records are flagged `is_demo=True`. The site labels them "Demo data" or "Awaiting
verification", so nothing is presented as verified today. That labelling is honest, but a public launch
with only demo data would still mislead students about what is offered, so verify first or keep the site
private.

## How to verify a record

1. Open the record in **Admin** (Countries, Universities, Programs, Scholarships, Deadline Center,
   Visa Center, Arrival, Cost figures).
2. Open its official source. Accept only the institution's or government's **own** website (a
   university domain, an embassy, an immigration authority, an official scholarship provider), never
   an agent, blog or aggregator.
3. Correct every field that differs. If a fact cannot be found on the official page, leave it empty:
   the site then says "not recorded" instead of guessing.
4. Put the exact page URL in the source field (not just the home page).
5. Press **Verify** (sets today's date as `last_verified`). Never verify a record you have not
   checked yourself.
6. Programs with no official page for that exact degree: delete or unpublish them rather than verify.

## Priority order

| Priority | What | Why |
|---|---|---|
| 1 | Visa rules, document and financial requirements | wrong visa information can cost a student the visa |
| 2 | Application deadlines (programs, universities, scholarships) | none are recorded yet; students need official dates |
| 3 | Programs: existence, title, language, intake, tuition | generated records may not exist in this exact form |
| 4 | Scholarships: eligibility, amount, deadline, status | |
| 5 | Admission requirements (grades, English tests) | |
| 6 | Cost-of-living figures and arrival information | |
| 7 | Country overviews (13 countries have no source link) | |

## Re-verification

| Data | Re-check |
|---|---|
| Deadlines, scholarship status | every intake cycle, and 4–6 weeks before each deadline |
| Visa rules, financial requirements | every 3 months, and whenever the authority announces changes |
| Tuition, cost figures | yearly, before the new academic year |
| Programs, universities, arrival guides | yearly |

## Per-record checklist

- [ ] Source is the official website of the university, provider or authority
- [ ] URL points to the exact page that states the fact
- [ ] Every date, amount and currency matches the source
- [ ] Academic year / intake on the page matches the record
- [ ] Fields that the source does not state are empty (not guessed)
- [ ] "Verify" pressed only after all of the above
