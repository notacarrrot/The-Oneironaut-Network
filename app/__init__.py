import os
from flask import Flask
from .blockchain import Blockchain
from . import db

def create_app():
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY='dev',
        DATABASE=os.path.join(app.instance_path, 'blockchain.db'),
    )

    # ensure the instance folder exists
    try:
        os.makedirs(app.instance_path)
    except OSError:
        pass

    db.init_app(app)

    app.blockchain = Blockchain(init_chain=False)

    from .routes import main as main_blueprint
    app.register_blueprint(main_blueprint)

    return app