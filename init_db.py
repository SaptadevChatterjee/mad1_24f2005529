from app import create_app, db
from app.models import User


def init_db():
    app = create_app()
    with app.app_context():
        # create all database tables based on the model definitions in models.py
        db.create_all()

        # check if an admin account already exists before creating one
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin_user = User(username='admin', password='adminpassword', role='Admin')
            db.session.add(admin_user)
            db.session.commit()
            print("Database initialized and Admin user created.")
        else:
            print("Admin user already exists.")


if __name__ == '__main__':
    init_db()
