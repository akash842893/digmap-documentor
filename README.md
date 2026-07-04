# DigMap Documentor

## Run locally

1. Create and activate a virtual environment.
2. Install dependencies: pip install -r requirements.txt
3. Start the app: python app.py

## Production deployment

- Use Gunicorn: gunicorn --workers 2 --bind 0.0.0.0:8000 wsgi:app
- Set environment variables from .env.example
- Ensure uploads and database paths are writable
- Use Nginx as a reverse proxy and TLS terminator
