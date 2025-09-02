from flask import Flask
from .blockchain import Blockchain

def create_app():
    app = Flask(__name__)

    app.blockchain = Blockchain()

    from .routes import main as main_blueprint
    app.register_blueprint(main_blueprint)

    return app
