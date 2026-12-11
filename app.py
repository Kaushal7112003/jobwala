from flask import Flask, render_template, request, redirect, session, flash, url_for,jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_mysqldb import MySQL
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import json
import logging
from sqlalchemy import func
import os
from datetime import datetime
from flask_migrate import Migrate
import re
from pathlib import Path
from urllib.parse import quote_plus
import ai_engine

BASE_DIR = Path(__file__).resolve().parent
env_file = BASE_DIR / ".env"
if env_file.exists():
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

# Configure the Flask app
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")
mysql_host = os.environ.get("MYSQL_HOST", "localhost")
mysql_user = os.environ.get("MYSQL_USER", "root")
mysql_password = os.environ.get("MYSQL_PASSWORD", "")
mysql_db = os.environ.get("MYSQL_DB", "demo")

app.config['SQLALCHEMY_DATABASE_URI'] = (
    f"mysql+pymysql://{mysql_user}:{quote_plus(mysql_password)}@{mysql_host}/{mysql_db}"
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MYSQL_HOST'] = mysql_host
app.config['MYSQL_USER'] = mysql_user
app.config['MYSQL_PASSWORD'] = mysql_password
app.config['MYSQL_DB'] = mysql_db
app.config['UPLOAD_FOLDER'] = 'static/uploads'  # Directory to save uploaded files
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif'}  # Allowed file types
# Configure logging
logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')
logging.basicConfig(level=logging.DEBUG)
# Initialize the database
if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])
db = SQLAlchemy(app)
migrate = Migrate(app, db)
mysql = MySQL(app)
# Define the User model
class User(db.Model):
    __tablename__ = 'user'
    sno = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(200), nullable=False)
    password = db.Column(db.String(500), nullable=False)
    email = db.Column(db.String(500), nullable=False, unique=True)
    last_name = db.Column(db.String(200), nullable=False)
    bio = db.Column(db.String(200), nullable=False)
    profile_img = db.Column(db.String(200), nullable=True)  # Path to uploaded profile image
    phone = db.Column(db.String(20), nullable=True) 
    def __repr__(self) -> str:
        return f"User({self.username}, {self.email})"


# Ensure tables are created
with app.app_context():
    try:
        db.create_all()
        logging.info("Database tables created successfully.")
    except Exception as e:
        logging.error(f"Error creating tables: {e}")

@app.route('/edit_profile/<username>', methods=['GET', 'POST'])
def edit_profile(username):
    if not session.get('loggedin') or not session.get('user_id'):
        flash('Please sign in as a candidate to edit your profile.', 'warning')
        return redirect('/login')

    user = db.session.get(User, session['user_id'])
    if not user or user.username.lower() != username.lower():
        flash('You are not authorized to edit this profile.', 'danger')
        return redirect(url_for('profile'))

    if request.method == 'POST':
        last_name = (request.form.get('last_name') or '').strip()
        bio = (request.form.get('bio') or '').strip()
        phone = (request.form.get('phone') or '').strip()
        profile_img = request.files.get('profile_img')

        if not all([last_name, bio, phone]):
            flash('All fields except the profile image are required.', 'error')
            return redirect(url_for('edit_profile', username=user.username))

        profile_img_path = user.profile_img
        if profile_img and profile_img.filename and allowed_file(profile_img.filename):
            filename = secure_filename(profile_img.filename)
            profile_img_path = os.path.join(app.config['UPLOAD_FOLDER'], filename).replace("\\", "/")
            profile_img.save(profile_img_path)

        user.last_name = last_name
        user.bio = bio
        user.phone = phone
        user.profile_img = profile_img_path

        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('profile'))

    return render_template('edit_profile.html', user=user)





def _normalize_logo_path(logo_path):
    """Normalize stored logo paths for browser rendering."""
    if not logo_path:
        return "/static/img/com-logo-1.jpg"
    cleaned = str(logo_path).replace("\\", "/").lstrip("./")
    if not cleaned.startswith("/"):
        cleaned = "/" + cleaned
    return cleaned


def _get_job_view_context():
    """Return filtered real jobs, categories, locations, and live counts from MySQL."""
    q = request.args.get("q", "").strip()
    category_filter = request.args.get("category", "").strip()
    location_filter = request.args.get("location", "").strip()
    job_type_filter = request.args.get("job_type", "").strip()

    query = Job.query
    if q:
        like_pattern = f"%{q}%"
        query = query.filter(
            db.or_(
                Job.job_name.ilike(like_pattern),
                Job.job_description.ilike(like_pattern),
                Job.category_name.ilike(like_pattern),
                Job.country_name.ilike(like_pattern),
            )
        )
    if category_filter:
        if category_filter.isdigit():
            query = query.filter(Job.category_id == int(category_filter))
        else:
            query = query.filter(Job.category_name.ilike(f"%{category_filter}%"))
    if location_filter:
        query = query.filter(Job.country_name.ilike(f"%{location_filter}%"))
    if job_type_filter:
        query = query.filter(Job.job_type.ilike(f"%{job_type_filter}%"))

    jobs = query.order_by(Job.date_posted.desc(), Job.id.desc()).all()
    categories = Category.query.order_by(Category.name.asc()).all()
    raw_locations = db.session.query(Job.country_name).distinct().all()
    locations = sorted({loc[0] for loc in raw_locations if loc[0]})

    counts_rows = (
        db.session.query(Job.category_name, func.count(Job.id))
        .group_by(Job.category_name)
        .all()
    )
    category_counts = {name: count for name, count in counts_rows}

    return {
        "jobs": jobs,
        "categories": categories,
        "locations": locations,
        "category_counts": category_counts,
        "filters": {
            "q": q,
            "category": category_filter,
            "location": location_filter,
            "job_type": job_type_filter,
        },
    }


@app.context_processor
def inject_jobwala_helpers():
    return {"normalize_logo": _normalize_logo_path}


# Public Landing Route
@app.route('/')
@app.route('/index2')
def index():
    applications = apply.query.all()
    ctx = _get_job_view_context()
    return render_template('index2.html', user=applications, **ctx)


@app.route('/about2')
def about2():
    return render_template('about2.html')  # Show the About page
   
@app.route('/contact2')
def contact2():
   return render_template('contact2.html')

@app.route('/about3')
def about3():
    return render_template('about3.html')  # Show the About page
   
@app.route('/contact3')
def contact3():
   return render_template('contact3.html')


@app.route('/job-list2')
@app.route('/job-list')
@app.route('/jobs')
def job_list2():
    ctx = _get_job_view_context()
    return render_template('job-list2.html', user=ctx["jobs"], **ctx)


@app.route('/job-detail2')
@app.route('/job-detail2/<int:job_id>')
@app.route('/job-detail')
@app.route('/job-detail/<int:job_id>')
def job_detail2(job_id=None):
    target_id = job_id or request.args.get("id", type=int)
    selected_job = db.session.get(Job, target_id) if target_id else Job.query.order_by(Job.date_posted.desc()).first()
    jobs = Job.query.order_by(Job.date_posted.desc()).all()
    return render_template('job-detail2.html', user=jobs, job=selected_job)

def _verify_password(stored_password: str, candidate_password: str) -> bool:
    """Verify either Werkzeug-hashed or legacy plain password."""
    if not stored_password or candidate_password is None:
        return False
    if stored_password.startswith(("pbkdf2:", "scrypt:")):
        return check_password_hash(stored_password, candidate_password)
    return stored_password == candidate_password


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        identifier = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''

        logging.debug(f"Login attempt with identifier: {identifier}")

        if not identifier or not password:
            flash('Please enter both username/email and password.', 'danger')
            return redirect(url_for('login'))

        user = User.query.filter(
            db.or_(
                func.lower(User.username) == identifier.lower(),
                func.lower(User.email) == identifier.lower(),
            )
        ).first()

        if user and _verify_password(user.password, password):
            # Upgrade legacy plain password to hash seamlessly on login
            if not user.password.startswith(("pbkdf2:", "scrypt:")):
                user.password = generate_password_hash(password)
                db.session.commit()

            session['loggedin'] = True
            session['user_id'] = user.sno
            session['username'] = user.username
            session.pop('company_id', None)
            session.pop('company_type', None)
            flash('Logged in successfully!', 'success')
            logging.info(f"User {user.username} logged in.")
            return redirect(url_for('dashboard'))

        flash('Invalid username/email or password!', 'danger')
        logging.warning(f"Invalid login for identifier: {identifier}")
        return redirect(url_for('login'))

    return render_template('login_register.html')


# Register route
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        email = (request.form.get('email') or '').strip()
        password = request.form.get('password') or ''
        confirm_password = request.form.get('confirm_password') or ''
        last_name = (request.form.get('last_name') or '').strip()
        bio = (request.form.get('bio') or '').strip()
        phone = (request.form.get('phone') or '').strip()

        if not username or not email or not password or not confirm_password:
            flash('All fields are required.', 'danger')
            return redirect(url_for('login', mode='register'))

        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return redirect(url_for('login', mode='register'))

        if User.query.filter(func.lower(User.email) == email.lower()).first():
            flash('Email already registered. Please sign in.', 'danger')
            return redirect(url_for('login'))

        if User.query.filter(func.lower(User.username) == username.lower()).first():
            flash('Username already taken. Please choose another.', 'danger')
            return redirect(url_for('login', mode='register'))

        try:
            new_user = User(
                username=username,
                email=email,
                password=generate_password_hash(password),
                last_name=last_name,
                bio=bio,
                profile_img=None,
                phone=phone,
            )
            db.session.add(new_user)
            db.session.commit()
            flash('Account created successfully! Please sign in.', 'success')
            logging.info(f"User registered: {username} ({email})")
            return redirect(url_for('login'))
        except Exception as e:
            logging.error(f"Error saving user to database: {e}")
            db.session.rollback()
            flash('An error occurred while creating your account. Please try again.', 'danger')
            return redirect(url_for('login', mode='register'))

    return render_template('login_register.html')
# Dashboard route
@app.route('/dashboard')
def dashboard():
    if session.get('loggedin') and session.get('user_id'):
        ctx = _get_job_view_context()
        return render_template('index.html', **ctx)
    if session.get('loggedin') and session.get('company_id'):
        return redirect(url_for('dashboard1'))
    flash('Please log in to access the candidate dashboard.', 'warning')
    return redirect(url_for('login'))


@app.route('/dashboard1')
def dashboard1():
    if session.get('loggedin') and session.get('company_id'):
        company_type = session.get('company_type', 'Unknown')
        ctx = _get_job_view_context()
        return render_template('index3.html', company_type=company_type, **ctx)
    flash('Please sign in with a company account to access the employer dashboard.', 'warning')
    return redirect(url_for('company1'))


@app.route('/about')
def about():
    if 'loggedin' in session:
        # Handle user or company-specific data
        company_type = session.get('company_type', None)  # Check if the logged-in entity is a company
        if company_type:  # If company-specific information exists
            return render_template('about.html', company_type=company_type)
        return render_template('about.html')  # General About page for users
    else:
        flash('Please log in to access this page.', 'warning')
        return redirect(url_for('login'))  # Redirect to user login


@app.route('/test')
def test():
    if 'loggedin' in session:
        # Fetch company_type from the session, defaulting to 'Unknown' if not set
        company_type = session.get('company_type', 'Unknown')
        return render_template('testimonial.html', company_type=company_type)  # Pass company_type to the template
    else:
        flash('Please log in to access this page.', 'warning')
        return redirect(url_for('login'))  # Ensure 'login' route exists


@app.route('/joblist')
def joblist():
    if 'loggedin' in session:
        company_type = session.get('company_type', 'Unknown')
        ctx = _get_job_view_context()
        return render_template('job-list.html', company_type=company_type, user=ctx["jobs"], **ctx)
    else:
        flash('Please log in to access this page.', 'warning')
        return redirect(url_for('login'))


@app.route('/jobdetail')
@app.route('/jobdetail/<int:job_id>')
def jobdetail(job_id=None):
    if 'loggedin' in session:
        company_type = session.get('company_type', 'Unknown')
        target_id = job_id or request.args.get("id", type=int)
        selected_job = db.session.get(Job, target_id) if target_id else Job.query.order_by(Job.date_posted.desc()).first()
        jobs = Job.query.order_by(Job.date_posted.desc()).all()
        return render_template('job-detail.html', company_type=company_type, user=jobs, job=selected_job)
    else:
        flash('Please log in to access this page.', 'warning')
        return redirect(url_for('login'))

@app.route('/contact')
def contact():
    if 'loggedin' in session:
        # Fetch company_type from the session, defaulting to 'Unknown' if not set
        company_type = session.get('company_type', 'Unknown')
        # Pass company_type to the template if necessary
        return render_template('contact.html', company_type=company_type)
    else:
        flash('Please log in to access this page.', 'warning')
        return redirect(url_for('login'))  # Ensure the 'login' route exists


@app.route('/error')
def error_page():
    if 'loggedin' in session:
        # Fetch company_type from the session, defaulting to 'Unknown' if not set
        company_type = session.get('company_type', 'Unknown')
        # Pass company_type to the template if needed
        return render_template('404.html', company_type=company_type)
    else:
        flash('Please log in to access this page.', 'warning')
        return redirect(url_for('login'))  # Ensure the 'login' route exists

@app.route('/category')
def category():
    if 'loggedin' in session:
        # Fetch company_type from the session, defaulting to 'Unknown' if not set
        company_type = session.get('company_type', 'Unknown')
        # Pass company_type to the template, if necessary
        return render_template('category.html', company_type=company_type)
    else:
        flash('Please log in to access this page.', 'warning')
        return redirect(url_for('login'))  # Ensure the 'login' route exists



def allowed_file(filename):
    """Check if the uploaded file has an allowed extension."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']
# Allowed file extensions for logo upload
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

# Model for Category
class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)

    def __repr__(self):
        return f"<Category {self.name}>"

# ✅ Create tables and insert default categories
with app.app_context():
    db.create_all()  # Ensures the 'category' table exists

    # Check if categories already exist to prevent duplication
    if not Category.query.first():
        categories = [
            "Marketing", "Customer Service", "Human Resources", 
            "Project Management", "Business Development", "Sales",
            "Engineering", "Finance", "Design", "Data Analytics", 
            "Product Management", "Operations", "Legal", "Research and Development"
        ]

        for category_name in categories:
            category = Category(name=category_name)
            db.session.add(category)

        db.session.commit()
        print("Categories added successfully!")
    else:
        print("Categories already exist. Skipping insertion.")

# Model for Job
class Job(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    job_name = db.Column(db.String(100), nullable=False)
    country_name = db.Column(db.String(100), nullable=False)
    min_salary = db.Column(db.Integer, nullable=False)
    max_salary = db.Column(db.Integer, nullable=False)
    job_type = db.Column(db.String(50), nullable=False)
    job_description = db.Column(db.Text, nullable=False)
    Responsibility = db.Column(db.Text, nullable=False)
    logo_path = db.Column(db.String(255))
    Qualifications = db.Column(db.Text, nullable=False)
    date_posted = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Foreign key for Category
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    category_name = db.Column(db.String(100), nullable=False)
    
    category = db.relationship('Category', backref='jobs')  # Define relationship

    def __repr__(self):
        return f"<Job {self.job_name}>"


def _seed_initial_jobs():
    """Populate initial realistic jobs in MySQL if the job table is empty."""
    if Job.query.first():
        return

    categories_by_name = {c.name: c for c in Category.query.all()}
    fallback_cat = Category.query.first()
    if not fallback_cat:
        return

    sample_jobs = [
        {
            "job_name": "Full-Stack Python & Flask Developer",
            "country_name": "Jaipur, India",
            "min_salary": 45000,
            "max_salary": 75000,
            "job_type": "Full Time",
            "job_description": "Build and scale modular Flask web applications, RESTful APIs, and MySQL-backed dashboards with clean responsive UI.",
            "Responsibility": "Design SQLAlchemy models, build Jinja2/Bootstrap views, optimize MySQL queries, and write automated tests.",
            "Qualifications": "Python 3, Flask, MySQL, HTML5/CSS3, JavaScript, Bootstrap 5, Git.",
            "logo_path": "static/img/com-logo-1.jpg",
            "category": "Engineering",
        },
        {
            "job_name": "AI / Generative AI & RAG Engineer",
            "country_name": "Bengaluru, India",
            "min_salary": 70000,
            "max_salary": 120000,
            "job_type": "Full Time",
            "job_description": "Architect retrieval-augmented generation (RAG) pipelines, semantic search, and agentic workflows for enterprise intelligence tools.",
            "Responsibility": "Build vector indexes with FAISS/Chroma, evaluate prompt pipelines, and integrate LLM APIs safely.",
            "Qualifications": "Python, LLM APIs, RAG architectures, Embeddings, SQL/Vector DBs.",
            "logo_path": "static/img/com-logo-2.jpg",
            "category": "Research and Development",
        },
        {
            "job_name": "Data Analytics & SQL Specialist",
            "country_name": "Remote, India",
            "min_salary": 40000,
            "max_salary": 68000,
            "job_type": "Full Time",
            "job_description": "Transform recruitment and product telemetry into clear business insights, cohort dashboards, and KPI tracking.",
            "Responsibility": "Write optimized MySQL analytical queries, build reporting pipelines, and present weekly insights.",
            "Qualifications": "SQL, Python (Pandas), Data Visualization, Statistics.",
            "logo_path": "static/img/com-logo-3.jpg",
            "category": "Data Analytics",
        },
        {
            "job_name": "Frontend UI/UX & Bootstrap Designer",
            "country_name": "Delhi NCR, India",
            "min_salary": 35000,
            "max_salary": 55000,
            "job_type": "Part Time",
            "job_description": "Craft responsive, accessible, and smoothly animated web interfaces for modern SaaS and job portal products.",
            "Responsibility": "Design component systems, implement CSS animations, and collaborate closely with Flask backend engineers.",
            "Qualifications": "HTML5, CSS3, Bootstrap 5, JavaScript ES6, Figma.",
            "logo_path": "static/img/com-logo-4.jpg",
            "category": "Design",
        },
        {
            "job_name": "Digital Marketing & Growth Associate",
            "country_name": "Mumbai, India",
            "min_salary": 30000,
            "max_salary": 50000,
            "job_type": "Full Time",
            "job_description": "Drive candidate and employer acquisition through SEO, content campaigns, and conversion analytics.",
            "Responsibility": "Manage campaign funnels, optimize landing pages, and track acquisition ROI.",
            "Qualifications": "SEO/SEM, Analytics, Content Strategy, Communication.",
            "logo_path": "static/img/com-logo-5.jpg",
            "category": "Marketing",
        },
        {
            "job_name": "Associate Product Manager (Career Tech)",
            "country_name": "Pune, India",
            "min_salary": 55000,
            "max_salary": 90000,
            "job_type": "Full Time",
            "job_description": "Own feature discovery, user journeys, and roadmap execution for AI-assisted job discovery tools.",
            "Responsibility": "Conduct user interviews, write crisp PRDs, and partner with engineering and design.",
            "Qualifications": "Product Thinking, SQL basics, Wireframing, Agile Delivery.",
            "logo_path": "static/img/com-logo-1.jpg",
            "category": "Product Management",
        },
        {
            "job_name": "Python Backend Intern",
            "country_name": "Jaipur, India",
            "min_salary": 15000,
            "max_salary": 25000,
            "job_type": "Part Time",
            "job_description": "Join our engineering team to build Flask endpoints, PDF resume parsers, and automated test suites.",
            "Responsibility": "Assist with API routes, database migrations, and bug fixes.",
            "Qualifications": "Python fundamentals, basic SQL, Git, eagerness to learn.",
            "logo_path": "static/img/com-logo-2.jpg",
            "category": "Engineering",
        },
        {
            "job_name": "Talent Acquisition & HR Coordinator",
            "country_name": "Hyderabad, India",
            "min_salary": 32000,
            "max_salary": 52000,
            "job_type": "Full Time",
            "job_description": "Coordinate candidate screening, interview scheduling, and campus hiring drives with partner companies.",
            "Responsibility": "Source candidates, manage job listings, and streamline onboarding.",
            "Qualifications": "HR Operations, Communication, ATS tools.",
            "logo_path": "static/img/com-logo-3.jpg",
            "category": "Human Resources",
        },
    ]

    for item in sample_jobs:
        cat = categories_by_name.get(item["category"], fallback_cat)
        db.session.add(
            Job(
                job_name=item["job_name"],
                country_name=item["country_name"],
                min_salary=item["min_salary"],
                max_salary=item["max_salary"],
                job_type=item["job_type"],
                job_description=item["job_description"],
                Responsibility=item["Responsibility"],
                logo_path=item["logo_path"],
                Qualifications=item["Qualifications"],
                category_id=cat.id,
                category_name=cat.name,
            )
        )
    db.session.commit()


with app.app_context():
    db.create_all()
    _seed_initial_jobs()

# Utility function to check allowed file extensions for logos
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# POST route for posting a job
@app.route('/post', methods=['GET', 'POST'])
def post():
    if not session.get('loggedin') or not session.get('company_id'):
        flash('Please sign in with a company account to post a job.', 'warning')
        return redirect(url_for('company1'))

    if True:
        if request.method == 'POST':
            # Collect form data
            job_name = request.form.get('job_name')
            country_name = request.form.get('country_name')
            min_salary = request.form.get('min_salary')
            max_salary = request.form.get('max_salary')
            job_type = request.form.get('job_type')
            job_description = request.form.get('job_description')
            Responsibility = request.form.get('Responsibility')
            company_logo = request.files.get('company_logo')
            Qualifications = request.form.get('Qualifications')
            category = request.form.get('category')  # Get selected category

            # Validate required fields
            if not all([job_name, country_name, min_salary, max_salary, job_type, job_description, Responsibility, Qualifications, category]):
                flash('All fields are required except the logo.', 'error')
                return redirect('/post')

            # Validate salary input
            try:
                min_salary = int(min_salary)
                max_salary = int(max_salary)
                if min_salary > max_salary:
                    flash('Minimum salary cannot be greater than maximum salary.', 'error')
                    return redirect('/post')
            except ValueError:
                flash('Salary must be a valid number.', 'error')
                return redirect('/post')

            # Handle file upload for the logo
            logo_path = None
            if company_logo and allowed_file(company_logo.filename):
                filename = secure_filename(company_logo.filename)
                logo_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                company_logo.save(logo_path)

            # Fetch the category object from the database
            category_obj = Category.query.filter_by(id=category).first()
            if not category_obj:
                flash('Category does not exist.', 'error')
                return redirect('/post')

            # Save the new job post to the database
            new_job = Job(
                job_name=job_name,
                country_name=country_name,
                min_salary=min_salary,
                max_salary=max_salary,
                job_type=job_type,
                job_description=job_description,
                Responsibility=Responsibility,
                logo_path=logo_path,
                Qualifications=Qualifications,
                category_id=category_obj.id,  # Save the category ID
                category_name=category_obj.name,  # Save the category name
            )
            db.session.add(new_job)
            db.session.commit()

            flash('Job posted successfully!', 'success')
            return redirect('/dashboard1')  # Redirect to dashboard after successful posting

        # Fetch all categories for the dropdown list
        categories = Category.query.all()
        return render_template('post_a_job.html', categories=categories)  # Render template with categories
    flash('You must be logged in to post a job.', 'error')
    return redirect('/login')  # Redirect to login if the user is not logged in

# API endpoint to get all job postings
@app.route('/api/jobs', methods=['GET'])
def get_jobs():
    jobs = Job.query.order_by(Job.date_posted.desc(), Job.id.desc()).all()
    return jsonify([
        {
            "id": job.id,
            "job_name": job.job_name,
            "country_name": job.country_name,
            "min_salary": job.min_salary,
            "max_salary": job.max_salary,
            "job_type": job.job_type,
            "job_description": job.job_description,
            "Responsibility": job.Responsibility,
            "logo_path": _normalize_logo_path(job.logo_path),
            "Qualifications": job.Qualifications,
            "category_id": job.category_id,
            "category_name": job.category_name,
            "date_posted": job.date_posted.strftime("%Y-%m-%d %H:%M:%S") if job.date_posted else "",
        } for job in jobs
    ])

# Route to update job post
@app.route('/u_post/<int:id>', methods=['GET', 'POST'])
def u_post(id):
    if not session.get('loggedin') or not session.get('company_id'):
        flash('Please sign in with a company account to update job posts.', 'warning')
        return redirect(url_for('company1'))

    cur = mysql.connection.cursor()

    # Fetch existing job data to pre-fill the form
    cur.execute("SELECT * FROM job WHERE id = %s", (id,))
    user = cur.fetchone()

    # Fetch all categories to populate the category dropdown
    cur.execute("SELECT * FROM category")
    categories = cur.fetchall()

    if request.method == 'POST':
        # Get form data for updating job
        job_name = request.form['job_name']
        country_name = request.form['country_name']
        min_salary = request.form['min_salary']
        max_salary = request.form['max_salary']
        job_type = request.form['job_type']
        job_description = request.form['job_description']
        Responsibility = request.form['Responsibility']
        company_logo = request.files['company_logo']
        Qualifications = request.form['Qualifications']
        category = request.form.get('category')

        # Handle logo file if uploaded
        if company_logo:
            company_logo_filename = secure_filename(company_logo.filename)
            logo_path = os.path.join(app.config['UPLOAD_FOLDER'], company_logo_filename)
            company_logo.save(logo_path)
        else:
            logo_path = user['logo_path']

        # Fetch category object based on selected category
        category_obj = Category.query.filter_by(id=category).first()
        if not category_obj:
            flash('Category does not exist.', 'error')
            return redirect(f'/u_post/{id}')

        # Update job details in the database
        cur.execute("""
            UPDATE job SET
                job_name = %s,
                country_name = %s,
                min_salary = %s,
                max_salary = %s,
                job_type = %s,
                job_description = %s,
                Responsibility = %s,
                logo_path = %s,
                Qualifications = %s,
                category_id = %s,
                category_name = %s
            WHERE id = %s
        """, (job_name, country_name, min_salary, max_salary, job_type, job_description, Responsibility, logo_path, Qualifications, category_obj.id, category_obj.name, id))

        mysql.connection.commit()
        cur.close()

        return redirect(url_for('job_detail2', id=id))

    cur.close()
    return render_template('update_post.html', user=user, categories=categories)

class company(db.Model):
    __tablename__ = 'companys'  # Ensure this matches your database table name
    sno = db.Column(db.Integer, primary_key=True)
    companyname = db.Column(db.String(200), nullable=False)
    password = db.Column(db.String(500), nullable=False)
    email = db.Column(db.String(500), nullable=False, unique=True)
    company_type = db.Column(db.String(500), nullable=False)


    def __repr__(self) -> str:
        return f"company({self.companyname}, {self.email}, {self.company_type})"

# Ensure tables are created
with app.app_context():
    try:
        db.create_all()
        logging.info("Database tables created successfully.")
    except Exception as e:
        logging.error(f"Error creating tables: {e}")

@app.route('/company', methods=['GET', 'POST'])
def company1():
    if request.method == 'POST':
        companyname = (request.form.get('companyname') or '').strip()
        password = request.form.get('password') or ''

        if not companyname or not password:
            flash('Company name/email and password are required.', 'danger')
            return redirect(url_for('company1'))

        company_record = company.query.filter(
            db.or_(
                func.lower(company.companyname) == companyname.lower(),
                func.lower(company.email) == companyname.lower(),
            )
        ).first()

        if company_record and _verify_password(company_record.password, password):
            if not company_record.password.startswith(("pbkdf2:", "scrypt:")):
                company_record.password = generate_password_hash(password)
                db.session.commit()

            session['loggedin'] = True
            session['company_id'] = company_record.sno
            session['company_type'] = company_record.company_type
            session.pop('user_id', None)

            flash('Logged in successfully!', 'success')
            logging.info(f"Company {company_record.companyname} logged in.")
            return redirect(url_for('dashboard1'))

        flash('Invalid company name/email or password!', 'danger')
        logging.warning(f"Invalid login for company: {companyname}")
        return redirect(url_for('company1'))

    return render_template('company.html')


# Register route
@app.route('/register1', methods=['GET', 'POST'])
def register1():
    if request.method == 'POST':
        companyname = (request.form.get('companyname') or '').strip()
        email = (request.form.get('email') or '').strip()
        password = request.form.get('password') or ''
        company_type = (request.form.get('company_type') or '').strip()

        if not companyname or not email or not password or not company_type:
            flash('All fields are required.', 'danger')
            return redirect(url_for('company1', mode='register'))

        if company.query.filter(func.lower(company.email) == email.lower()).first():
            flash('Email already registered. Please sign in.', 'danger')
            return redirect(url_for('company1'))

        try:
            new_company = company(
                companyname=companyname,
                email=email,
                password=generate_password_hash(password),
                company_type=company_type,
            )
            db.session.add(new_company)
            db.session.commit()
            flash('Company account created! Please sign in.', 'success')
            logging.info(f"company registered: {companyname} ({email}) with type {company_type}")
            return redirect(url_for('company1'))
        except Exception as e:
            logging.error(f"Error saving company to database: {e}")
            db.session.rollback()
            flash('An error occurred while creating your account. Please try again.', 'danger')
            return redirect(url_for('company1', mode='register'))

    return render_template('company.html')

def allowed_file(filename):
    """Check if the uploaded file has an allowed extension."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

class apply(db.Model):
    __tablename__ = 'apply' 
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(12),nullable=False)
    email = db.Column(db.String(100), nullable=False)
    city = db.Column(db.String(30), nullable=False)
    state= db.Column(db.String(30), nullable=False)
    apply_position = db.Column(db.String(100), nullable=False)
    work_time = db.Column(db.String(100), nullable=False)
    desired_pay = db.Column(db.Float, nullable=True)
    avalible_date=db.Column(db.Date,nullable=False)
    college=db.Column(db.String(150), nullable=True)
    department=db.Column(db.String(150), nullable=True)
    E_start_date=db.Column(db.Date, nullable=True)
    E_end_date=db.Column(db.Date, nullable=True)
    company_name=db.Column(db.String(150), nullable=True)
    position = db.Column(db.String(100), nullable=False)
    ex_start_date=db.Column(db.Date, nullable=False)
    ex_end_date=db.Column(db.Date, nullable=False)
    cv=db.Column(db.String(100),nullable=False)
    cv_cover=db.Column(db.String(100),nullable=False)
    date_posted = db.Column(db.Date,nullable=True )

    def __repr__(self):
        return f"<apply {self.name}>"

# Create the database and table
with app.app_context():
    db.create_all()

# Allowed file extensions
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif','pdf'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Route to handle job posting
@app.route('/create_post', methods=['GET', 'POST'])
def create_post():
    if not session.get('loggedin'):
        flash('Please sign in to submit a job application.', 'warning')
        return redirect(url_for('login'))

    if True:
        if request.method == 'POST':
            # Validate input fields
            name = request.form['name']
            last_name = request.form['Last_name']
            phone = request.form['phone']
            email = request.form['email']
            city = request.form['city']
            state = request.form['state']
            apply_position = request.form['apply_position']
            work_time = request.form['worktime']
            desired_pay = request.form['desired_pay']
            avalible_date = request.form['avalible_date']
            college = request.form['college']
            department = request.form['department']
            E_start_date = request.form['E_start_date']
            E_end_date = request.form['E_end_date']
            company_name = request.form['company_name']
            position = request.form['position']
            ex_start_date = request.form['ex_start_date']
            ex_end_date = request.form['ex_end_date']

            cv = request.files.get('cv')
            cv_cover = request.files.get('cv_cover')

            date_posted = request.form['date_posted']
            # Check required fields
            if not all([name, last_name, phone, email, city, state, apply_position, work_time, desired_pay,
                        avalible_date, college, department, E_start_date, E_end_date, company_name, position,
                        ex_start_date, ex_end_date, cv, cv_cover, date_posted]):
                flash('All fields are required except the logo.', 'error')
                return redirect('/create_post')

            # Handle file uploads safely
            cv_path = ""
            cv_cover_path = ""
            if cv and cv.filename and allowed_file(cv.filename):
                filename = secure_filename(cv.filename)
                cv_path = os.path.join(app.config['UPLOAD_FOLDER'], filename).replace("\\", "/")
                cv.save(cv_path)
            if cv_cover and cv_cover.filename and allowed_file(cv_cover.filename):
                filename = secure_filename(cv_cover.filename)
                cv_cover_path = os.path.join(app.config['UPLOAD_FOLDER'], filename).replace("\\", "/")
                cv_cover.save(cv_cover_path)

            # Save the application in the database
            new_apply = apply(
              
                name=name,
                last_name=last_name,
                phone=phone,
                email=email,
                city=city,
                state=state,
                apply_position=apply_position,
                work_time=work_time,
                desired_pay=desired_pay,
                avalible_date=datetime.strptime(avalible_date, "%Y-%m-%d"),
                college=college,
                department=department,
                E_start_date=datetime.strptime(E_start_date, "%Y-%m-%d") if E_start_date else None,
                E_end_date=datetime.strptime(E_end_date, "%Y-%m-%d") if E_end_date else None,
                company_name=company_name,
                position=position,
                ex_start_date=datetime.strptime(ex_start_date, "%Y-%m-%d"),
                ex_end_date=datetime.strptime(ex_end_date, "%Y-%m-%d"),
                cv=cv_path,
                cv_cover=cv_cover_path,
                date_posted=datetime.strptime(date_posted, "%Y-%m-%d")
            )

            db.session.add(new_apply)
            db.session.commit()  # This saves the record to the database
            flash('Job posted successfully!', 'success')
            return redirect('/dashboard')

        return render_template('apply.html')  # Make sure this template exists



@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if session.get('loggedin') and session.get('user_id'):
        user_id = session['user_id']
        user = db.session.get(User, user_id)
        if not user:
            session.clear()
            return redirect('/login')

        if request.method == 'POST':
            username = request.form.get('username')
            email = request.form.get('email')
            last_name = request.form.get('last_name')
            bio = request.form.get('bio')
            phone = request.form.get('phone')  # Retrieve the phone from the form
            profile_img = request.files.get('profile_img')

            # Validate input fields
            if not all([username, email, last_name, bio, phone]):  # Ensure phone is also validated
                flash('All fields except the profile image are required.', 'danger')
                return redirect('/profile')

            # Validate phone number format
            if not validate_phone(phone):
                flash('Invalid phone number format. Please use a valid format.', 'danger')
                return redirect('/profile')

            # Handle file upload for profile image
            profile_img_path = user.profile_img  # Keep existing image by default
            if profile_img and allowed_file(profile_img.filename):  # Check if the file is allowed
                filename = secure_filename(profile_img.filename)
                profile_img_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                profile_img.save(profile_img_path)  # Save the uploaded image to the folder

                # Store just the filename in the database
                user.profile_img = filename

            # Update user fields in the database
            user.username = username
            user.email = email
            user.last_name = last_name
            user.bio = bio
            user.phone = phone  # Update phone number

            db.session.commit()  # Commit the changes to the database
            flash('Profile updated successfully!', 'success')
            return redirect('/dashboard')  # Redirect to the dashboard after updating

        return render_template('profile.html', user=user)  # Render the profile template and pass the user

    flash('You must be logged in to access the profile.', 'danger')
    return redirect('/login')  # Redirect to login if the user is not logged in


def validate_phone(phone):
    # Example: Validate phone number format (e.g., (123) 456-7890 or 123-456-7890)
    phone_regex = re.compile(r'^\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}$')
    return phone_regex.match(phone)

def allowed_file(filename):
    # Define allowed file extensions for the profile image (e.g., .jpg, .png, .jpeg)
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/logout')
def logout():
    # Check if the user is a company user BEFORE clearing the session
    if 'company_type' in session:
        flash('You have been logged out from the company dashboard.', 'info')
        session.clear()
        return redirect(url_for('company1'))  # Redirect back to company login
    else:
        flash('You have been logged out.', 'info')
        session.clear()
        return redirect(url_for('login'))  # Redirect to user login
    


# ==================== INTEGRATED AI CAREER HUB (MY-SQL + AI ENGINE) ====================

class ResumeAnalysis(db.Model):
    __tablename__ = 'resume_analyses'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=True)
    filename = db.Column(db.String(255), nullable=False, default='pasted_resume.txt')
    raw_text = db.Column(db.Text, nullable=False)
    ats_score = db.Column(db.Integer, nullable=False, default=0)
    skills_json = db.Column(db.Text, nullable=False, default='[]')
    feedback_json = db.Column(db.Text, nullable=False, default='{}')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class CareerRoadmap(db.Model):
    __tablename__ = 'career_roadmaps'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=True)
    target_role = db.Column(db.String(160), nullable=False)
    tasks_json = db.Column(db.Text, nullable=False, default='[]')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class MockInterviewLog(db.Model):
    __tablename__ = 'mock_interview_logs'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=True)
    target_role = db.Column(db.String(160), nullable=False)
    question = db.Column(db.Text, nullable=False)
    user_answer = db.Column(db.Text, nullable=False)
    score = db.Column(db.Integer, nullable=False, default=5)
    feedback = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class ApplicationTracker(db.Model):
    __tablename__ = 'application_tracker'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=True)
    company_name = db.Column(db.String(160), nullable=False)
    role_title = db.Column(db.String(160), nullable=False)
    status = db.Column(db.String(40), nullable=False, default='Saved')
    notes = db.Column(db.Text, nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


with app.app_context():
    db.create_all()


@app.route('/ai-hub')
def ai_hub():
    if not session.get('loggedin'):
        flash('Please sign in to access the Jobwala AI Career Hub.', 'warning')
        return redirect(url_for('login'))
    jobs = Job.query.order_by(Job.date_posted.desc(), Job.id.desc()).all()
    uid = session.get('user_id')
    latest_resume = (
        ResumeAnalysis.query.filter_by(user_id=uid).order_by(ResumeAnalysis.created_at.desc()).first()
        if uid else ResumeAnalysis.query.order_by(ResumeAnalysis.created_at.desc()).first()
    )
    latest_roadmap = (
        CareerRoadmap.query.filter_by(user_id=uid).order_by(CareerRoadmap.created_at.desc()).first()
        if uid else CareerRoadmap.query.order_by(CareerRoadmap.created_at.desc()).first()
    )
    interview_logs = (
        MockInterviewLog.query.filter_by(user_id=uid).order_by(MockInterviewLog.created_at.desc()).limit(6).all()
        if uid else MockInterviewLog.query.order_by(MockInterviewLog.created_at.desc()).limit(6).all()
    )
    tracker_items = (
        ApplicationTracker.query.filter_by(user_id=uid).order_by(ApplicationTracker.updated_at.desc()).all()
        if uid else ApplicationTracker.query.order_by(ApplicationTracker.updated_at.desc()).all()
    )

    parsed_resume = None
    matched_jobs = []
    if latest_resume:
        skills = json.loads(latest_resume.skills_json or '[]')
        fb = json.loads(latest_resume.feedback_json or '{}')
        parsed_resume = {
            "id": latest_resume.id,
            "filename": latest_resume.filename,
            "ats_score": latest_resume.ats_score,
            "skills": skills,
            "strengths": fb.get("strengths", []),
            "improvements": fb.get("improvements", []),
        }
        matched_jobs = ai_engine.match_jobs_and_gaps(latest_resume.raw_text, skills, jobs)

    roadmap_data = None
    if latest_roadmap:
        roadmap_data = {
            "id": latest_roadmap.id,
            "target_role": latest_roadmap.target_role,
            "tasks": json.loads(latest_roadmap.tasks_json or '[]'),
        }

    return render_template(
        'ai_hub.html',
        jobs=jobs,
        parsed_resume=parsed_resume,
        matched_jobs=matched_jobs,
        roadmap=roadmap_data,
        interview_logs=interview_logs,
        tracker_items=tracker_items,
    )


@app.route('/api/ai/analyze-resume', methods=['POST'])
def api_analyze_resume():
    if not session.get('loggedin'):
        return jsonify({"error": "Please sign in first."}), 401
    uploaded = request.files.get('resume_pdf')
    pasted_text = (request.form.get('resume_text') or '').strip()
    if not pasted_text and request.is_json:
        pasted_text = (request.get_json(silent=True) or {}).get('resume_text', '').strip()

    filename = 'pasted_resume.txt'
    extracted_text = pasted_text
    if uploaded and uploaded.filename:
        filename = secure_filename(uploaded.filename)
        file_bytes = uploaded.read()
        pdf_text = ai_engine.extract_pdf_text(file_bytes, filename)
        if pdf_text:
            extracted_text = pdf_text

    if not extracted_text or len(extracted_text.strip()) < 15:
        return jsonify({"error": "Please upload a readable PDF/TXT resume or paste at least a short resume summary."}), 400

    analysis = ai_engine.analyze_resume(extracted_text)
    jobs = Job.query.order_by(Job.date_posted.desc(), Job.id.desc()).all()
    matches = ai_engine.match_jobs_and_gaps(extracted_text, analysis["skills"], jobs)

    record = ResumeAnalysis(
        user_id=session.get('user_id'),
        filename=filename,
        raw_text=extracted_text[:20000],
        ats_score=analysis["ats_score"],
        skills_json=json.dumps(analysis["skills"]),
        feedback_json=json.dumps({
            "strengths": analysis["strengths"],
            "improvements": analysis["improvements"],
        }),
    )
    db.session.add(record)
    db.session.commit()

    return jsonify({
        "analysis_id": record.id,
        "filename": filename,
        "analysis": analysis,
        "matches": matches,
    })


@app.route('/api/ai/roadmap', methods=['POST'])
def api_generate_roadmap():
    if not session.get('loggedin'):
        return jsonify({"error": "Please sign in first."}), 401
    payload = request.get_json(silent=True) or {}
    job_id = payload.get('job_id')
    target_role = (payload.get('target_role') or '').strip()
    missing_skills = payload.get('missing_skills') or []

    if job_id:
        job = db.session.get(Job, int(job_id))
        if job:
            target_role = job.job_name
            if not missing_skills:
                job_skills = ai_engine.extract_skills(f"{job.job_name} {job.job_description} {job.Qualifications}")
                latest = ResumeAnalysis.query.order_by(ResumeAnalysis.created_at.desc()).first()
                have = {s.lower() for s in json.loads(latest.skills_json)} if latest else set()
                missing_skills = [s for s in job_skills if s.lower() not in have]

    if not target_role:
        target_role = "Full-Stack Python & AI Developer"

    tasks = ai_engine.build_career_roadmap(target_role, missing_skills)
    roadmap = CareerRoadmap(
        user_id=session.get('user_id'),
        target_role=target_role,
        tasks_json=json.dumps(tasks),
    )
    db.session.add(roadmap)
    db.session.commit()

    return jsonify({
        "id": roadmap.id,
        "target_role": roadmap.target_role,
        "tasks": tasks,
    }), 201


@app.route('/api/ai/roadmap/<int:roadmap_id>/toggle', methods=['POST'])
def api_toggle_roadmap_task(roadmap_id):
    if not session.get('loggedin'):
        return jsonify({"error": "Please sign in first."}), 401
    roadmap = db.session.get(CareerRoadmap, roadmap_id)
    if not roadmap:
        return jsonify({"error": "Roadmap not found"}), 404
    payload = request.get_json(silent=True) or {}
    week = payload.get('week')
    tasks = json.loads(roadmap.tasks_json or '[]')
    for t in tasks:
        if t.get('week') == week:
            t['completed'] = not bool(t.get('completed'))
    roadmap.tasks_json = json.dumps(tasks)
    db.session.commit()
    return jsonify({"id": roadmap.id, "tasks": tasks})


@app.route('/api/ai/mock-interview', methods=['POST'])
def api_mock_interview():
    if not session.get('loggedin'):
        return jsonify({"error": "Please sign in first."}), 401
    payload = request.get_json(silent=True) or {}
    job_id = payload.get('job_id')
    turn_index = int(payload.get('turn_index') or 0)
    action = payload.get('action', 'question')

    job = db.session.get(Job, int(job_id)) if job_id else Job.query.first()
    job_name = job.job_name if job else "Full-Stack Python Developer"
    req_skills = ai_engine.extract_skills(f"{job.job_name} {job.job_description} {job.Qualifications}") if job else ["Python", "Flask", "MySQL"]

    if action == 'question':
        q = ai_engine.get_interview_question(job_name, req_skills, turn_index)
        return jsonify({"job_name": job_name, "question": q, "turn_index": turn_index})

    question = (payload.get('question') or '').strip()
    answer = (payload.get('answer') or '').strip()
    if not answer:
        return jsonify({"error": "Please enter your answer before submitting."}), 400

    evaluation = ai_engine.evaluate_interview_answer(job_name, question, answer, req_skills)
    log = MockInterviewLog(
        user_id=session.get('user_id'),
        target_role=job_name,
        question=question,
        user_answer=answer,
        score=evaluation["score"],
        feedback=evaluation["feedback"],
    )
    db.session.add(log)
    db.session.commit()

    next_q = ai_engine.get_interview_question(job_name, req_skills, turn_index + 1)
    return jsonify({
        "evaluation": evaluation,
        "next_question": next_q,
        "next_turn_index": turn_index + 1,
    })


@app.route('/api/ai/tracker', methods=['GET', 'POST'])
def api_application_tracker():
    if not session.get('loggedin'):
        return jsonify({"error": "Please sign in first."}), 401
    if request.method == 'GET':
        items = ApplicationTracker.query.order_by(ApplicationTracker.updated_at.desc()).all()
        return jsonify([
            {
                "id": i.id,
                "company_name": i.company_name,
                "role_title": i.role_title,
                "status": i.status,
                "notes": i.notes or "",
            } for i in items
        ])

    payload = request.get_json(silent=True) or {}
    company_name = (payload.get('company_name') or '').strip()
    role_title = (payload.get('role_title') or '').strip()
    status = (payload.get('status') or 'Saved').strip()
    notes = (payload.get('notes') or '').strip()
    if not company_name or not role_title:
        return jsonify({"error": "Company name and role title are required."}), 400

    item = ApplicationTracker(
        user_id=session.get('user_id'),
        company_name=company_name,
        role_title=role_title,
        status=status,
        notes=notes,
    )
    db.session.add(item)
    db.session.commit()
    return jsonify({
        "id": item.id,
        "company_name": item.company_name,
        "role_title": item.role_title,
        "status": item.status,
        "notes": item.notes or "",
    }), 201


@app.route('/api/ai/tracker/<int:track_id>', methods=['PATCH', 'DELETE'])
def api_application_tracker_item(track_id):
    if not session.get('loggedin'):
        return jsonify({"error": "Please sign in first."}), 401
    item = db.session.get(ApplicationTracker, track_id)
    if not item:
        return jsonify({"error": "Tracker entry not found"}), 404
    if request.method == 'DELETE':
        db.session.delete(item)
        db.session.commit()
        return jsonify({"deleted": True})
    payload = request.get_json(silent=True) or {}
    if 'status' in payload:
        item.status = payload['status']
    if 'notes' in payload:
        item.notes = payload['notes']
    db.session.commit()
    return jsonify({"id": item.id, "status": item.status})


@app.route('/quick-apply/<int:job_id>', methods=['POST'])
def quick_apply(job_id):
    if not session.get('loggedin'):
        flash('Please sign in to apply for jobs.', 'warning')
        return redirect(url_for('login'))

    job = db.session.get(Job, job_id)
    if not job:
        flash('Job listing not found.', 'danger')
        return redirect('/joblist')

    name = (request.form.get('name') or session.get('username') or '').strip()
    email = (request.form.get('email') or '').strip()
    phone = (request.form.get('phone') or '').strip()
    notes = (request.form.get('notes') or '').strip()
    cv = request.files.get('cv')

    if not name or not email or not phone:
        flash('Name, email, and phone are required to apply.', 'danger')
        return redirect(url_for('jobdetail' if session.get('user_id') else 'job_detail2', job_id=job_id))

    cv_path = ""
    if cv and cv.filename and allowed_file(cv.filename):
        filename = secure_filename(cv.filename)
        cv_path = os.path.join(app.config['UPLOAD_FOLDER'], filename).replace("\\", "/")
        cv.save(cv_path)

    today = datetime.utcnow().date()
    new_apply = apply(
        name=name,
        last_name='-',
        phone=phone[:12],
        email=email,
        city=job.country_name.split(',')[0][:30],
        state='India',
        apply_position=job.job_name,
        work_time=job.job_type,
        desired_pay=float(job.min_salary),
        avalible_date=today,
        college='-',
        department='-',
        company_name=job.category_name,
        position=job.job_name,
        ex_start_date=today,
        ex_end_date=today,
        cv=cv_path,
        cv_cover='',
        date_posted=today,
    )
    db.session.add(new_apply)

    tracker = ApplicationTracker(
        user_id=session.get('user_id'),
        company_name=f"{job.category_name} ({job.country_name})",
        role_title=job.job_name,
        status='Applied',
        notes=notes or f"Quick applied by {name} ({email})",
    )
    db.session.add(tracker)
    db.session.commit()

    flash(f'Successfully applied for {job.job_name}!', 'success')
    if session.get('user_id'):
        return redirect('/my-applications')
    return redirect(url_for('job_detail2', job_id=job_id))


@app.route('/my-applications')
def my_applications():
    if not session.get('loggedin') or not session.get('user_id'):
        flash('Please sign in as a candidate to view your applications.', 'warning')
        return redirect(url_for('login'))
    tracked = ApplicationTracker.query.filter_by(user_id=session['user_id']).order_by(ApplicationTracker.updated_at.desc()).all()
    return render_template('my_applications.html', tracked=tracked)


@app.route('/company-applications')
def company_applications():
    if not session.get('loggedin') or not session.get('company_id'):
        flash('Please sign in with a company account to view applicants.', 'warning')
        return redirect(url_for('company1'))
    jobs = Job.query.order_by(Job.date_posted.desc()).all()
    applications = apply.query.order_by(apply.id.desc()).all()
    return render_template('company_applications.html', jobs=jobs, applications=applications)


if __name__ == "__main__":
    app.run(debug=True)
