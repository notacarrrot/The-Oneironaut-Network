import hashlib
import json
import sqlite3
from time import time
from urllib.parse import urlparse
import requests

from .wallet import Wallet

class Blockchain(object):
    def __init__(self, db_file="blockchain.db"):
        self.db_file = db_file
        self.conn = sqlite3.connect(self.db_file)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

        self.current_transactions = []
        self.chain = []
        self.nodes = set()
        self.stakes = {}

        self._load_data()

        if not self.chain:
            # Create the genesis block
            self.new_block(previous_hash="1", validator="genesis_validator", connection_tag="genesis_connection")

    def _create_tables(self):
        c = self.conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                idx INTEGER NOT NULL,
                timestamp REAL NOT NULL,
                validator TEXT NOT NULL,
                connection_tag TEXT NOT NULL,
                previous_hash TEXT NOT NULL
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                block_id INTEGER NOT NULL,
                author_node TEXT NOT NULL,
                dream_hash TEXT NOT NULL,
                sender_public_key TEXT NOT NULL,
                signature TEXT NOT NULL,
                FOREIGN KEY (block_id) REFERENCES blocks (id)
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS transaction_tags (
                transaction_id INTEGER NOT NULL,
                tag TEXT NOT NULL,
                FOREIGN KEY (transaction_id) REFERENCES transactions (id)
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS nodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                address TEXT NOT NULL UNIQUE
            )
        """)
        self.conn.commit()

    def _load_data(self):
        c = self.conn.cursor()
        c.execute("SELECT * FROM blocks ORDER BY idx ASC")
        blocks = c.fetchall()
        for block_row in blocks:
            c.execute("SELECT * FROM transactions WHERE block_id = ?", (block_row['id'],))
            tx_rows = c.fetchall()
            transactions = []
            for tx_row in tx_rows:
                c.execute("SELECT tag FROM transaction_tags WHERE transaction_id = ?", (tx_row['id'],))
                tags = [row['tag'] for row in c.fetchall()]
                transactions.append({
                    "author_node": tx_row['author_node'],
                    "dream_tags": tags,
                    "dream_hash": tx_row['dream_hash'],
                    "sender_public_key": tx_row['sender_public_key'],
                    "signature": tx_row['signature'],
                })
            self.chain.append({
                "index": block_row['idx'],
                "timestamp": block_row['timestamp'],
                "transactions": transactions,
                "validator": block_row['validator'],
                "connection_tag": block_row['connection_tag'],
                "previous_hash": block_row['previous_hash']
            })
        c.execute("SELECT address FROM nodes")
        self.nodes = {row['address'] for row in c.fetchall()}

    def register_node(self, address):
        parsed_url = urlparse(address)
        netloc = parsed_url.netloc
        if netloc not in self.nodes:
            c = self.conn.cursor()
            c.execute("INSERT INTO nodes (address) VALUES (?)", (netloc,))
            self.conn.commit()
            self.nodes.add(netloc)

    def valid_chain(self, chain):
        for block in chain:
            for tx in block['transactions']:
                if not self._verify_transaction(tx):
                    return False
        return True

    def _verify_transaction(self, transaction):
        # For the genesis block reward, the signature is not verified
        if transaction['sender_public_key'] == "0":
            return True
        return Wallet.verify_signature(transaction['sender_public_key'], transaction['signature'], transaction['dream_hash'])

    def resolve_conflicts(self):
        # ...
        return False

    def new_block(self, validator, connection_tag, previous_hash=None):
        block_index = len(self.chain) + 1
        timestamp = time()
        previous_hash = previous_hash or self.hash(self.last_block)

        c = self.conn.cursor()
        c.execute("INSERT INTO blocks (idx, timestamp, validator, connection_tag, previous_hash) VALUES (?, ?, ?, ?, ?)",
                  (block_index, timestamp, validator, connection_tag, previous_hash))
        block_id = c.lastrowid

        for tx in self.current_transactions:
            c.execute("INSERT INTO transactions (block_id, author_node, dream_hash, sender_public_key, signature) VALUES (?, ?, ?, ?, ?)",
                      (block_id, tx['author_node'], tx['dream_hash'], tx['sender_public_key'], tx['signature']))
            tx_id = c.lastrowid
            for tag in tx['dream_tags']:
                c.execute("INSERT INTO transaction_tags (transaction_id, tag) VALUES (?, ?)", (tx_id, tag))
        
        self.conn.commit()

        block = {
            "index": block_index,
            "timestamp": timestamp,
            "transactions": self.current_transactions,
            "validator": validator,
            "connection_tag": connection_tag,
            "previous_hash": previous_hash,
        }
        self.current_transactions = []
        self.chain.append(block)
        return block

    def new_transaction(self, author_node, dream_tags, dream_hash, sender_public_key, signature):
        self.current_transactions.append(
            {
                "author_node": author_node,
                "dream_tags": dream_tags,
                "dream_hash": dream_hash,
                "sender_public_key": sender_public_key,
                "signature": signature,
            }
        )
        if not self.chain:
            return 1
        return self.last_block["index"] + 1

    @property
    def last_block(self):
        if not self.chain:
            return None
        return self.chain[-1]

    @staticmethod
    def hash(block):
        block_string = json.dumps(block, sort_keys=True).encode()
        return hashlib.sha256(block_string).hexdigest()

    def select_validator(self):
        return "validator_1"
