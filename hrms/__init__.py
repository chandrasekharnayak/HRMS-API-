import os
from flask import Flask
from dotenv import load_dotenv

from .extensions import db, migrate, login_manager, jwt, cors
from .models import User
from .web.routes import web_bp
from .api.routes import api_bp
from .seed import seed_cli

def create_app():
    load_dotenv()
    app = Flask(__name__, instance_relative_config=True)

    os.makedirs(app.instance_path, exist_ok=True)

    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret")
    app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY", "dev-jwt-secret")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", f"sqlite:///{os.path.join(app.instance_path, 'hrms.db')}")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # JWT: allow testing token expiry quickly by changing this
    from datetime import timedelta
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=1)  # 1 hour

    # Init extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    jwt.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": "*"}})

    # Register blueprints
    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    # CLI commands (seed)
    seed_cli(app)

    # Login manager
    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id))

    login_manager.login_view = "web.login"

    return app
