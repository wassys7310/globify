web: gunicorn -c gunicorn.conf.py wsgi:app
release: flask --app wsgi db upgrade
