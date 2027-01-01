# GymBook

Web application built with **Django 6.1**, **HTML5**, **CSS3**, and **Vanilla JavaScript** for tracking gym workouts, sets, reps, weight lifted per set/rep, and body results over time.

## Current Milestone (Step 1)
- Environment-ready configuration for **Render** (free Web Service), **Neon** (free PostgreSQL), and **Cloudinary** (free image/progress photo storage), with local **SQLite** and **FileSystemStorage** fallbacks.
- Authentication flow (`Register`, `Login` with username or email, `Logout` via POST).
- Authenticated landing screen displaying **"Welcome to Body Build Tracking"**.

## Local Development Setup

```bash
# 1. Create and activate a virtual environment (optional if packages are installed)
python -m venv .venv
.venv\Scripts\activate  # Windows PowerShell: .venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Apply database migrations (uses SQLite locally by default)
python manage.py migrate

# 4. Run the test suite
python manage.py test

# 5. Start the development server
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser.

## Free Cloud Deployment (Render + Neon + Cloudinary)

1. **Neon PostgreSQL (Database)**:
   - Create a free Neon project and copy your **Connection String** (pooled `-pooler` URL with `?sslmode=require`).
   - `gymtracker/settings.py` parses `DATABASE_URL` via `dj-database-url` with SSL required, connection health checks, and `DISABLE_SERVER_SIDE_CURSORS=True` for Neon's PgBouncer pooler.

2. **Cloudinary (Profile & Progress Photos)**:
   - Create a free Cloudinary account and copy your `CLOUDINARY_URL` (`cloudinary://<api_key>:<api_secret>@<cloud_name>`).
   - When `CLOUDINARY_URL` (or `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`) is set, Django switches `STORAGES["default"]` to `cloudinary_storage.storage.MediaCloudinaryStorage`.

3. **Render (Web Service)**:
   - Push this repository to GitHub.
   - On Render, create a **New Web Service** (or use **Blueprint** with `render.yaml`) on the **Free** plan:
     - **Build Command**: `bash build.sh` (or `./build.sh`)
     - **Start Command**: `gunicorn gymtracker.wsgi:application`
     - **Health Check Path**: `/health/`
   - Add environment variables:
     - `SECRET_KEY` (generated random string)
     - `DEBUG` = `False`
     - `DATABASE_URL` = your Neon PostgreSQL connection string
     - `CLOUDINARY_URL` = your Cloudinary URL
