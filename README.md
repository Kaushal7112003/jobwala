# Jobwala — Recruitment & AI Career Hub Platform

A full-stack **Naukri.com-style job portal** built with **Python, Flask, MySQL, and Bootstrap**, supporting both job seekers and recruiters alongside an integrated **AI Career Hub**.

## Features
- **Dual Authentication:** Separate Candidate (`User`) and Employer (`company`) registration, login, and role-protected dashboards.
- **Real Job Search & Filtering:** Search live MySQL job listings by keyword, 14 categories, location, and job type (`Full Time`, `Part Time`).
- **Quick Apply & Application Tracking:** Direct job applications with CV/cover-letter uploads, `/my-applications` for candidates, and `/company-applications` for employers.
- **AI Career Hub (`/ai-hub`):** PDF resume upload & text extraction (`pypdf`), ATS scoring, skill extraction, job-match gap analysis, personalized weekly roadmaps, mock interview evaluation, and application tracking.
- **REST Endpoint:** `GET /api/jobs` returns live normalized job listings.

## Local Setup
1. Copy `.env.example` to `.env` and set your MySQL credentials (`MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB`).
2. Install dependencies:
   ```bash
   pip install flask flask-sqlalchemy flask-mysqldb flask-migrate pymysql pypdf
   ```
3. Run the app:
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000/`.
