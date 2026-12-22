# Globify

A study abroad website where students compare countries, universities, programs and scholarships, and keep their applications, documents and deadlines in one place.

**Live site:** https://globify-ye6s.onrender.com (free server, so the first visit can take a minute or more)

![Globify home page](docs/redesign/screenshots/phase3_home_desktop.png)

## Features

**Students**
- Search and filter universities, programs and scholarships, and compare them side by side
- Track applications, documents, tasks and deadlines from one dashboard
- Check entry requirements and plan a budget
- Prepare for the visa and for arrival

**Experts**
- See assigned students and help them with their applications

**Administrators**
- Manage the catalogue, website content and users
- Review an audit log of important actions

![Student dashboard with demo data](docs/redesign/screenshots/phase4_student_dashboard.png)

## Tech stack

| Part | Technology |
| --- | --- |
| Backend | Python, Flask, SQLAlchemy, Flask-Login, Flask-WTF, Flask-Migrate |
| Database | SQLite for development, PostgreSQL on the live site |
| Pages | Jinja2, HTML, CSS, JavaScript |
| Tests | pytest, 900+ automated tests |
| Hosting | Render, with a Neon PostgreSQL database |

## Run it on your computer

You need Python 3.10 or newer and Git.

```bash
git clone https://github.com/wassys7310/globify.git
cd globify
python -m venv venv

# Windows
venv\Scripts\activate
# macOS or Linux
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env          # Windows: copy .env.example .env

python seed.py                # creates the database and demo data
python run.py                 # opens on http://127.0.0.1:5000
```

Demo logins work only on your own computer, not on the live site. The password for all of them is `Demo-Pass-2026`.

| Role | Email |
| --- | --- |
| Student | `student@example.com` |
| Expert | `expert@example.com` |
| Admin | `admin@example.com` |

Run the tests with:

```bash
pytest
```

## Security

- Each role can open only its own pages
- CSRF protection on forms
- Important actions are written to an audit log
- Secrets are read from environment variables and are not stored in this repository

## Project structure

```text
app/          Routes, models, forms, services, templates and static files
migrations/   Database changes
seed_data/    Starter catalogue and demo data
tests/        Automated tests
docs/         Guides and screenshots
deploy/       Server files
```

## More documentation

- [Developer guide](docs/DEVELOPER_GUIDE.md): every feature, setting and design decision in detail
- [Updating the live site](docs/UPDATING.md)
- [Hosting on Render](docs/RENDER_DEPLOYMENT.md)
- [Running on your own server](DEPLOYMENT_GUIDE.md)

## About this project

This is a personal project by [Waseem Akram](https://github.com/wassys7310), a B.Tech Computer Science student. It was built with a lot of help from an AI coding assistant (Claude).

Globify gives guidance and information only. It does not promise admission, visas or scholarships, so always check details on the official websites.
