from flask import Blueprint, render_template, redirect, url_for, request, flash, current_app, send_from_directory
from werkzeug.utils import secure_filename
import os
from flask_login import login_user, logout_user, login_required, current_user
from .models import db, User, Student, Company, Drive, Application
from datetime import datetime, date

# Using Blueprints to split auth (login/register) and main (dashboards/features) into separate sections
auth = Blueprint('auth', __name__)
main = Blueprint('main', __name__)


# ---- LOGIN / LOGOUT ----

@auth.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        # look up the user record in the database
        user = User.query.filter_by(username=username).first()

        if user and user.password == password:
            # block access if account has been deactivated by admin
            if not user.is_active:
                flash('Your account has been deactivated/blacklisted.', 'danger')
                return redirect(url_for('auth.login'))

            # companies also need to be approved before they can log in
            if user.role == 'Company':
                if not user.company_profile.is_approved:
                    flash('Your company registration is pending approval.', 'warning')
                    return redirect(url_for('auth.login'))

            login_user(user)
            return redirect(url_for('main.index'))
        else:
            flash('Invalid username or password.', 'danger')

    return render_template('login.html')


@auth.route('/register/student', methods=['GET', 'POST'])
def register_student():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        name = request.form.get('name')
        email = request.form.get('email')
        contact = request.form.get('contact')
        department = request.form.get('department')

        # check that the username isn't already taken
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('auth.register_student'))

        # create the login account first
        new_user = User(username=username, password=password, role='Student')
        db.session.add(new_user)
        # flush() assigns the new_user.id without actually committing yet,
        # so the student profile can reference it right away
        db.session.flush()

        # then link the full student details to that account
        new_student = Student(user_id=new_user.id, name=name, email=email, contact=contact, department=department)
        db.session.add(new_student)
        db.session.commit()

        flash('Registration successful. Please login.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('register_student.html')


@auth.route('/register/company', methods=['GET', 'POST'])
def register_company():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        name = request.form.get('name')
        hr_contact = request.form.get('hr_contact')
        website = request.form.get('website')

        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('auth.register_company'))

        new_user = User(username=username, password=password, role='Company')
        db.session.add(new_user)
        db.session.flush()

        # company profiles start as unapproved - admin has to review them first
        new_company = Company(user_id=new_user.id, name=name, hr_contact=hr_contact, website=website)
        db.session.add(new_company)
        db.session.commit()

        flash('Registration successful. Wait for Admin approval.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('register_company.html')


@auth.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('auth.login'))


# ---- ROUTING / HOME ----

# Central redirect - sends each user to their respective dashboard based on role
@main.route('/')
def index():
    if current_user.is_authenticated:
        if current_user.role == 'Admin':
            return redirect(url_for('main.admin_dash'))
        elif current_user.role == 'Company':
            return redirect(url_for('main.company_dash'))
        else:
            return redirect(url_for('main.student_dash'))
    return redirect(url_for('auth.login'))


# ---- ADMIN ROUTES ----

@main.route('/admin/dashboard')
@login_required
def admin_dash():
    if current_user.role != 'Admin':
        return "Unauthorized", 403

    # quick summary numbers for the dashboard stat cards
    stats = {
        'students': Student.query.count(),
        'companies': Company.query.count(),
        # only count drives that are actively live (Approved), not pending or closed
        'drives': Drive.query.filter_by(status='Approved').count(),
        'applications': Application.query.count()
    }

    # pending items need admin action before they go live
    pending_companies = Company.query.filter_by(is_approved=False).all()
    pending_drives = Drive.query.filter_by(status='Pending').all()

    # search bar: filter students and companies by name
    search_query = request.args.get('q', '')
    if search_query:
        all_companies = Company.query.filter(Company.name.ilike(f'%{search_query}%')).all()
        student_query = Student.query.filter(
            (Student.name.ilike(f'%{search_query}%')) |
            (Student.id.cast(db.String).ilike(f'%{search_query}%'))
        )
        all_students = student_query.all()
    else:
        all_companies = Company.query.all()
        all_students = Student.query.all()

    return render_template('admin_dash.html', stats=stats,
                           pending_companies=pending_companies,
                           pending_drives=pending_drives,
                           companies=all_companies,
                           students=all_students,
                           search_query=search_query)


@main.route('/admin/history')
@login_required
def admin_history():
    if current_user.role != 'Admin':
        return "Unauthorized", 403

    # show newest entries first
    all_drives = Drive.query.order_by(Drive.created_at.desc()).all()
    all_applications = Application.query.order_by(Application.application_date.desc()).all()

    return render_template('admin_history.html', drives=all_drives, applications=all_applications)


@main.route('/admin/student/<int:id>/delete')
@login_required
def admin_delete_student(id):
    if current_user.role != 'Admin':
        return "Unauthorized", 403

    student = Student.query.get_or_404(id)
    # remove all their applications first to avoid orphaned records in the database
    Application.query.filter_by(student_id=student.id).delete()
    user = student.user
    db.session.delete(student)
    db.session.delete(user)
    db.session.commit()
    flash(f'Student {student.name} permanently deleted.', 'warning')
    return redirect(url_for('main.admin_dash'))


@main.route('/admin/company/<int:id>/delete')
@login_required
def admin_delete_company(id):
    if current_user.role != 'Admin':
        return "Unauthorized", 403

    company = Company.query.get_or_404(id)
    # clean up all drives and their applications before removing the company
    for drive in company.drives:
        Application.query.filter_by(drive_id=drive.id).delete()
        db.session.delete(drive)

    user = company.user
    db.session.delete(company)
    db.session.delete(user)
    db.session.commit()
    flash(f'Company {company.name} permanently deleted.', 'warning')
    return redirect(url_for('main.admin_dash'))


@main.route('/admin/company/<int:id>/<action>')
@login_required
def admin_company_action(id, action):
    if current_user.role != 'Admin':
        return "Unauthorized", 403

    company = Company.query.get_or_404(id)
    if action == 'approve':
        company.is_approved = True
        flash(f'Company {company.name} approved.', 'success')
    elif action == 'reject':
        # rejected companies are fully removed from the system
        db.session.delete(company.user)
        db.session.delete(company)
        flash('Company registration rejected and removed.', 'warning')
    elif action == 'blacklist':
        # blacklisting just disables the login - the data stays in the database
        company.user.is_active = False
        flash(f'Company {company.name} blacklisted.', 'danger')

    db.session.commit()
    return redirect(url_for('main.admin_dash'))


@main.route('/admin/drive/<int:id>/approve')
@login_required
def admin_approve_drive(id):
    if current_user.role != 'Admin':
        return "Unauthorized", 403

    drive = Drive.query.get_or_404(id)
    drive.status = 'Approved'
    db.session.commit()
    flash(f'Placement drive for {drive.job_title} approved.', 'success')
    return redirect(url_for('main.admin_dash'))


@main.route('/admin/student/<int:id>/blacklist')
@login_required
def admin_blacklist_student(id):
    if current_user.role != 'Admin':
        return "Unauthorized", 403

    student = Student.query.get_or_404(id)
    student.user.is_active = False
    db.session.commit()
    flash(f'Student {student.name} blacklisted.', 'danger')
    return redirect(url_for('main.admin_dash'))


# ---- COMPANY ROUTES ----

@main.route('/company/dashboard')
@login_required
def company_dash():
    if current_user.role != 'Company':
        return "Unauthorized", 403

    company = current_user.company_profile
    drives = Drive.query.filter_by(company_id=company.id).all()
    return render_template('company_dash.html', company=company, drives=drives)


@main.route('/company/drive/create', methods=['GET', 'POST'])
@login_required
def create_drive():
    if current_user.role != 'Company':
        return "Unauthorized", 403

    if request.method == 'POST':
        deadline_str = request.form.get('application_deadline')
        deadline = datetime.strptime(deadline_str, '%Y-%m-%d').date() if deadline_str else None

        # validate that the deadline is in the future
        if deadline and deadline < date.today():
            flash('Error: Application deadline cannot be in the past!', 'danger')
            return render_template('create_drive.html', today=date.today().isoformat())

        new_drive = Drive(
            company_id=current_user.company_profile.id,
            job_title=request.form.get('job_title'),
            job_description=request.form.get('job_description'),
            eligibility_criteria=request.form.get('eligibility_criteria'),
            salary=request.form.get('salary'),
            location=request.form.get('location'),
            application_deadline=deadline,
            status='Pending'  # starts as pending until admin approves it
        )
        db.session.add(new_drive)
        db.session.commit()
        flash('Drive created and sent for Admin approval.', 'info')
        return redirect(url_for('main.company_dash'))

    # pass today's date to the template so the date picker restricts past dates
    return render_template('create_drive.html', today=date.today().isoformat())


@main.route('/company/drive/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_drive(id):
    if current_user.role != 'Company':
        return "Unauthorized", 403

    drive = Drive.query.get_or_404(id)
    # make sure the company editing this drive actually owns it
    if drive.company_id != current_user.company_profile.id:
        return "Unauthorized", 403

    if request.method == 'POST':
        deadline_str = request.form.get('application_deadline')
        drive.job_title = request.form.get('job_title')
        drive.job_description = request.form.get('job_description')
        drive.eligibility_criteria = request.form.get('eligibility_criteria')
        drive.salary = request.form.get('salary')
        drive.location = request.form.get('location')

        if deadline_str:
            new_date = datetime.strptime(deadline_str, '%Y-%m-%d').date()
            if new_date < date.today():
                flash('Error: New deadline cannot be in the past!', 'danger')
                return render_template('edit_drive.html', drive=drive, today=date.today().isoformat())
            drive.application_deadline = new_date

        db.session.commit()
        flash('Placement drive updated successfully.', 'success')
        return redirect(url_for('main.company_dash'))

    return render_template('edit_drive.html', drive=drive, today=date.today().isoformat())


@main.route('/company/drive/<int:id>/close')
@login_required
def close_drive(id):
    if current_user.role != 'Company':
        return "Unauthorized", 403

    drive = Drive.query.get_or_404(id)
    if drive.company_id != current_user.company_profile.id:
        return "Unauthorized", 403

    drive.status = 'Closed'
    db.session.commit()
    flash(f'Drive for {drive.job_title} has been closed.', 'info')
    return redirect(url_for('main.company_dash'))


@main.route('/company/drive/<int:id>/applications')
@login_required
def view_drive_applications(id):
    if current_user.role != 'Company':
        return "Unauthorized", 403

    drive = Drive.query.get_or_404(id)
    if drive.company_id != current_user.company_profile.id:
        return "Unauthorized", 403

    return render_template('drive_applications.html', drive=drive)


@main.route('/application/<int:id>/status/<status>')
@login_required
def update_application_status(id, status):
    application = Application.query.get_or_404(id)
    # only the company that owns this drive can change applicant statuses
    if current_user.role == 'Company' and application.drive.company_id == current_user.company_profile.id:
        application.status = status
        db.session.commit()
        flash(f'Application status updated to {status}.', 'success')
    else:
        return "Unauthorized", 403

    return redirect(url_for('main.view_drive_applications', id=application.drive_id))


# ---- STUDENT ROUTES ----

@main.route('/student/dashboard')
@login_required
def student_dash():
    if current_user.role != 'Student':
        return "Unauthorized", 403

    student = current_user.student_profile
    # fetch approved drives and exclude ones the student already applied to
    approved_drives = Drive.query.filter_by(status='Approved').all()
    applied_drive_ids = [app.drive_id for app in student.applications]
    available_drives = [d for d in approved_drives if d.id not in applied_drive_ids]

    return render_template('student_dash.html', student=student, available_drives=available_drives)


@main.route('/student/apply/<int:drive_id>')
@login_required
def apply_to_drive(drive_id):
    if current_user.role != 'Student':
        return "Unauthorized", 403

    student = current_user.student_profile
    drive = Drive.query.get_or_404(drive_id)

    # reject the application if the deadline has already passed
    # note: drive.application_deadline is a DateTime, so we call .date() to compare with today
    if drive.application_deadline and drive.application_deadline.date() < date.today():
        flash('The application deadline for this drive has passed.', 'danger')
        return redirect(url_for('main.student_dash'))

    # prevent submitting the same application twice
    existing = Application.query.filter_by(student_id=student.id, drive_id=drive_id).first()
    if existing:
        flash('You have already applied for this drive.', 'warning')
        return redirect(url_for('main.student_dash'))

    new_app = Application(student_id=student.id, drive_id=drive_id)
    db.session.add(new_app)
    db.session.commit()
    flash('Application submitted successfully!', 'success')
    return redirect(url_for('main.student_dash'))


@main.route('/student/history')
@login_required
def student_history():
    if current_user.role != 'Student':
        return "Unauthorized", 403

    student = current_user.student_profile
    return render_template('student_history.html', student=student)


@main.route('/student/profile', methods=['GET', 'POST'])
@login_required
def student_profile():
    if current_user.role != 'Student':
        return "Unauthorized", 403

    student = current_user.student_profile

    if request.method == 'POST':
        student.department = request.form.get('department')
        cgpa_val = request.form.get('cgpa')
        if cgpa_val:
            student.cgpa = float(cgpa_val)

        # handle resume file upload if one was submitted with the form
        if 'resume' in request.files:
            file = request.files['resume']
            if file and file.filename != '':
                # secure_filename strips out any dangerous characters from the filename
                filename = secure_filename(f"student_{student.id}_{file.filename}")
                file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], filename))
                student.resume_path = filename

        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('main.student_profile'))

    return render_template('student_profile.html', student=student)


@main.route('/download/resume/<int:student_id>')
@login_required
def download_resume(student_id):
    # only Admin and Company users should be able to download CVs
    if current_user.role not in ['Admin', 'Company']:
        return "Unauthorized", 403

    student = Student.query.get_or_404(student_id)
    if not student.resume_path:
        flash('This student has not uploaded a resume yet.', 'warning')
        return redirect(request.referrer or url_for('main.admin_dash'))

    # as_attachment=True tells the browser to download the file rather than open it inline
    return send_from_directory(
        current_app.config['UPLOAD_FOLDER'],
        student.resume_path,
        as_attachment=True
    )
