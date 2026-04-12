# VITS Academic Management System

VITS Academic Management System (Vignan Institute of Technology and Science) is a full-stack College ERP final-year project built with Django, SQLite, HTML/CSS, and Bootstrap.

## Features

- Role-based login system: Admin, HOD, Faculty, Student
- Dual authentication:
  - Username/password login (all users)
  - Face login (students only)
- Modules with CRUD + pagination:
  - Student Management
  - Faculty Management
  - Attendance System
  - Examination System
  - Fee Management
  - Placement Management
  - Notification System
  - Timetable Module
  - Dashboard
  - Activity Logs
- Dashboard analytics using Chart.js
- Reports:
  - Student CSV export
  - Attendance PDF export
- Notification email alerts (SMTP supported)
- Secure patterns:
  - `login_required` protection
  - CSRF in forms
  - POST-only logout

## Tech Stack

- Backend: Django
- Database: SQLite
- Frontend: HTML, CSS, Bootstrap
- AI Feature: OpenCV + face_recognition

## Installation

```bash
pip install -r requirements.txt
```

## Run

```bash
python manage.py migrate
python manage.py runserver
```

## Email Alert Setup (Required for Real Inbox Delivery)

Low-attendance alerts currently use each student's `email` as the parent/guardian email.

Set environment variables in PowerShell before running the server:

```powershell
$env:EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend"
$env:EMAIL_HOST="smtp.gmail.com"
$env:EMAIL_PORT="587"
$env:EMAIL_USE_TLS="true"
$env:EMAIL_HOST_USER="your_email@gmail.com"
$env:EMAIL_HOST_PASSWORD="your_app_password"
$env:DEFAULT_FROM_EMAIL="your_email@gmail.com"
```

Then run:

```bash
python manage.py runserver
```

Notes:
- For Gmail, use an App Password (not your normal account password).
- Without valid SMTP credentials, Django cannot deliver real emails.

## Face Login Setup Notes

1. Create users and assign roles in Django admin.
2. For student face login, create Student records and link each student to a Django user.
3. Login as Admin/HOD/Student and open Face Register.
4. Enter roll number and capture samples from webcam.
5. Use Login with Face on the login page.

## Campus Background Image

Add VITS campus image to:

`static/images/vits-campus.jpg`

This image is used as full-screen login background with dark blue gradient overlay and right-aligned glassmorphism login panel.

## Default Important Routes

- `/login/`
- `/face-login/`
- `/dashboard/`
- `/face-register/`
- `/module/students/`
- `/module/faculty/`
- `/module/attendance/`
- `/module/exams/`
- `/module/fees/`
- `/module/placements/`
- `/module/notifications/`
- `/module/timetable/`
- `/module/activity-logs/`

## Notes

- Face recognition depends on local webcam availability.
- In low-light conditions, face capture quality may drop.
- For production deployment, use PostgreSQL and proper media/static hosting.

## API-First Upgrade (Backend + Frontend)

The project now supports a decoupled architecture while preserving existing backend logic.

- Existing Django template views are still present as fallback.
- New JSON API endpoints are exposed under `/api/`.
- A new React frontend is available in `frontend/`.

### New API Endpoints

- `GET /api/health/`
- `GET /api/dashboard/`
- `POST /api/mark-attendance/`
- `GET /api/get-attendance/`
- `GET /api/generate-report/?type=pdf`
- `GET /api/generate-report/?type=json`

### Auth Model

- Frontend uses Firebase Authentication (Email/Password or Google).
- Backend accepts Firebase Bearer token (`Authorization: Bearer <idToken>`).
- Django session-auth still works for localhost/admin compatibility.

### Attendance API Payloads

Manual mode:

```json
{
  "mode": "manual",
  "date": "2026-04-12",
  "period": "P1",
  "subject": "Mathematics",
  "entries": [
    {"roll_number": "22891A0479", "status": "Present"},
    {"roll_number": "22891A04C2", "status": "Absent"}
  ]
}
```

Face mode (browser camera snapshot(s) as base64 data URLs):

```json
{
  "mode": "face",
  "date": "2026-04-12",
  "period": "P1",
  "subject": "Mathematics",
  "images": ["data:image/jpeg;base64,..."]
}
```

### Backend Environment

Copy `.env.example` to `.env` and configure values.

Important:
- `CORS_ALLOWED_ORIGINS` must include your Vercel domain.
- `CSRF_TRUSTED_ORIGINS` must include your frontend domain if cookies are used.
- For Firebase token verification, set either:
  - `FIREBASE_CREDENTIALS_FILE` (path to service account JSON), or
  - `FIREBASE_CREDENTIALS_JSON` (full JSON string in env var).

### Frontend Setup (React + Vite)

```bash
cd frontend
npm install
```

Create `.env` in `frontend/` from `.env.example` and fill:

- `VITE_API_BASE_URL`
- Firebase public config values

Recommended files:

- `frontend/.env` for local development (`http://127.0.0.1:8000/api`)
- `frontend/.env.production` for production (`https://your-backend-url.onrender.com/api`)

After changing env values, restart the Vite dev server.

Run locally:

```bash
npm run dev
```

### Deployment (Free Tier)

Backend (Render or Railway):
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn vits_ams.wsgi:application`
- Add environment variables from `.env.example`
- Add CORS trusted origin with your Vercel URL

Frontend (Vercel):
- Root directory: `frontend`
- Build command: `npm run build`
- Output directory: `dist`
- Set `VITE_API_BASE_URL` to deployed backend URL + `/api`

### Compatibility Promise

- Core face recognition functions remain intact.
- Existing attendance processing and report logic are preserved and wrapped via API.
- No database schema changes were introduced.

## Production Deployment Guide (Free Tier)

This project is configured for split deployment:

- Backend: Render or Railway
- Frontend: Vercel
- Auth: Firebase Authentication

### Backend on Render

Option A (recommended): use `render.yaml` in this repository.

1. Push code to GitHub.
2. Create a new Render Blueprint and select this repository.
3. In Render dashboard, set required secret env vars:
  - `DATABASE_URL` (Render PostgreSQL URL)
  - `CORS_ALLOWED_ORIGINS` (for example `https://your-app.vercel.app`)
  - `CSRF_TRUSTED_ORIGINS` (for example `https://your-app.vercel.app`)
  - `FIREBASE_CREDENTIALS_JSON` (full Firebase service-account JSON as one line)
  - `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` (if email needed)
4. Deploy. Build runs `build.sh`, which installs dependencies, runs migrations, and collects static files.

Option B: manual Web Service setup.

- Build command: `bash build.sh`
- Start command: `gunicorn vits_ams.wsgi:application --log-file -`

### Backend on Railway (alternative)

1. Create new project from GitHub repo.
2. Add PostgreSQL plugin and set `DATABASE_URL`.
3. Set same env vars listed above.
4. Build command: `pip install -r requirements.txt && python manage.py collectstatic --no-input && python manage.py migrate`
5. Start command: `gunicorn vits_ams.wsgi:application --log-file -`

### Frontend on Vercel

1. Import the repository to Vercel.
2. Set Root Directory to `frontend`.
3. Build command: `npm run build`
4. Output directory: `dist`
5. Configure env vars in Vercel project:
  - `VITE_API_BASE_URL=https://your-backend.onrender.com/api`
  - `VITE_FIREBASE_API_KEY`
  - `VITE_FIREBASE_AUTH_DOMAIN`
  - `VITE_FIREBASE_PROJECT_ID`
  - `VITE_FIREBASE_STORAGE_BUCKET`
  - `VITE_FIREBASE_MESSAGING_SENDER_ID`
  - `VITE_FIREBASE_APP_ID`

Set these under the Production environment in Vercel before deploying.

### Firebase Admin Credentials in Backend

- Preferred for cloud: set `FIREBASE_CREDENTIALS_JSON` to the full service-account JSON string.
- Local alternative: set `FIREBASE_CREDENTIALS_FILE` to a file path.

### CORS and API Connectivity

- Ensure backend `CORS_ALLOWED_ORIGINS` includes the Vercel domain.
- Ensure backend `CSRF_TRUSTED_ORIGINS` includes the same Vercel domain.
- Ensure frontend `VITE_API_BASE_URL` points to deployed backend `/api`.

### Critical End-to-End Test Checklist

After deployment, verify in order:

1. Login works from Vercel frontend (Email/Password or Google).
2. Dashboard loads from backend API without CORS errors.
3. Attendance mark API works with browser camera snapshots.
4. Attendance list API returns expected rows.
5. PDF report download works.
6. Backend logs show normal startup and no token verification errors.

### Important Free-Tier Notes

- Cold starts can delay first request by several seconds.
- Browser camera capture is done in frontend; server does not need webcam hardware.
- Keep `DEBUG=false` in production.
