from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from .models import db, User
import os


def create_app():
    app = Flask(__name__)

    # secret key is used by Flask to sign session cookies securely
    app.config['SECRET_KEY'] = 'your_secret_key_here'

    # SQLite database file will be created inside the instance/ folder automatically
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///placement.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # set up the folder where uploaded resume PDFs will be stored
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'uploads')
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

    db.init_app(app)

    # LoginManager handles session tracking - it knows who is logged in at any point
    login_manager = LoginManager()
    login_manager.login_view = 'auth.login'
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # register the auth blueprint (login, register, logout routes)
    from .routes import auth as auth_blueprint
    app.register_blueprint(auth_blueprint)

    # register the main blueprint (all dashboard and feature routes)
    from .routes import main as main_blueprint
    app.register_blueprint(main_blueprint)

    return app
