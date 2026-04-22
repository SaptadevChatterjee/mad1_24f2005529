# Importing the database extension and login manager helper
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

# db is the main SQLAlchemy object - all table definitions go through this
db = SQLAlchemy()

# The User table handles login credentials for all three types of users:
# Admin, Student, and Company. They all share the same login system.
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    # username must be unique - no two accounts can share the same one
    username = db.Column(db.String(50), unique=True, nullable=False)
    # stored as plain text for this project (real apps would hash this)
    password = db.Column(db.String(100), nullable=False)
    # role decides which dashboard the user sees after login
    role = db.Column(db.String(20), nullable=False)
    # set to False when admin wants to block/blacklist an account
    is_active = db.Column(db.Boolean, default=True)

    # These relationships let us access the Student or Company record
    # directly from a User object without writing extra queries
    student_profile = db.relationship('Student', backref='user', uselist=False)
    company_profile = db.relationship('Company', backref='user', uselist=False)


# Student table stores extra info specific to students - linked to User by user_id
class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), nullable=False)
    contact = db.Column(db.String(20))
    department = db.Column(db.String(100))
    cgpa = db.Column(db.Float)
    # stores the filename of the uploaded resume PDF (not the file itself)
    resume_path = db.Column(db.String(200))

    # backref='student' lets us access the student from the Application side too
    applications = db.relationship('Application', backref='student', lazy=True)


# Company table stores recruitment organization details - linked to User by user_id
class Company(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    hr_contact = db.Column(db.String(20))
    website = db.Column(db.String(100))
    description = db.Column(db.Text)
    # newly registered companies start as unapproved - admin must approve them
    is_approved = db.Column(db.Boolean, default=False)

    drives = db.relationship('Drive', backref='company', lazy=True)


# Drive represents a single job opening posted by a company
class Drive(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey('company.id'), nullable=False)
    job_title = db.Column(db.String(100), nullable=False)
    job_description = db.Column(db.Text)
    eligibility_criteria = db.Column(db.Text)
    salary = db.Column(db.String(50))
    location = db.Column(db.String(100))
    # last date students can apply (stored as a DateTime in the database)
    application_deadline = db.Column(db.DateTime)
    # status flow: Pending -> Approved -> Closed
    status = db.Column(db.String(20), default='Pending')
    # automatically records when the drive was first posted
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    applications = db.relationship('Application', backref='drive', lazy=True)


# Application is the link between a Student and a Drive - like a job application record
class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    drive_id = db.Column(db.Integer, db.ForeignKey('drive.id'), nullable=False)
    # timestamp of when the student submitted their application
    application_date = db.Column(db.DateTime, default=datetime.utcnow)
    # company can update this to: Applied, Shortlisted, Selected, or Rejected
    status = db.Column(db.String(20), default='Applied')
    # optional field for the company to leave notes against a candidate
    remark = db.Column(db.Text)
