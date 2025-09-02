import sqlite3
from flask import current_app, g

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            current_app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row

    return g.db

def close_db(e=None):
    db = g.pop('db', None)

    if db is not None:
        db.close()

def init_db(app):
    db = get_db()

    with app.open_resource('schema.sql') as f:
        db.executescript(f.read().decode('utf8'))

    # Create the genesis block after schema is initialized
    from .blockchain import Blockchain
    blockchain_instance = Blockchain(init_chain=False) # Don't load from DB yet
    blockchain_instance.new_block(transactions=[], previous_hash="1", validator="genesis_validator", connection_tag="genesis_connection")

def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)

import click
from flask.cli import with_appcontext

@click.command('init-db')
@with_appcontext
def init_db_command():
    "Clear the existing data and create new tables."
    init_db(current_app)
    click.echo('Initialized the database.')
