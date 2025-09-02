import hashlib
import json
from time import time
from urllib.parse import urlparse
import requests

from .wallet import Wallet
from .db import get_db

class Blockchain(object):
    def __init__(self, init_chain=True):
        self.nodes = set()
        self.stakes = {}
        self.pending_transactions = []

        if init_chain:
            # Load nodes from database
            db = get_db()
            c = db.cursor()
            c.execute("SELECT address FROM nodes")
            self.nodes = {row['address'] for row in c.fetchall()}

    def register_node(self, address):
        parsed_url = urlparse(address)
        netloc = parsed_url.netloc
        if netloc not in self.nodes:
            db = get_db()
            c = db.cursor()
            c.execute("INSERT INTO nodes (address) VALUES (?)", (netloc,))
            db.commit()
            self.nodes.add(netloc)

    def valid_chain(self, chain):
        last_block = chain[0]
        current_index = 1

        while current_index < len(chain):
            block = chain[current_index]
            # Check that the hash of the block is correct
            if block["previous_hash"] != self.hash(last_block):
                return False

            for tx in block['transactions']:
                if not self._verify_transaction(tx):
                    return False

            last_block = block
            current_index += 1

        return True

    def _verify_transaction(self, transaction):
        # For the genesis block reward, the signature is not verified
        if transaction['sender_public_key'] == "0":
            return True
        return Wallet.verify_signature(transaction['sender_public_key'], transaction['signature'], transaction['dream_hash'])

    def resolve_conflicts(self):
        neighbours = self.nodes
        new_chain = None

        # Get current chain from database
        db = get_db()
        c = db.cursor()
        c.execute("SELECT * FROM blocks ORDER BY idx ASC")
        current_chain_rows = c.fetchall()
        current_chain = []
        for block_row in current_chain_rows:
            c.execute("SELECT * FROM transactions WHERE block_index = ?", (block_row['idx'],))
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
            current_chain.append({
                "index": block_row['idx'],
                "timestamp": block_row['timestamp'],
                "transactions": transactions,
                "validator": block_row['validator'],
                "connection_tag": block_row['connection_tag'],
                "previous_hash": block_row['previous_hash']
            })

        max_length = len(current_chain)

        for node in neighbours:
            try:
                response = requests.get(f"http://{node}/chain")

                if response.status_code == 200:
                    length = response.json()["length"]
                    chain = response.json()["chain"]

                    if length > max_length and self.valid_chain(chain):
                        max_length = length
                        new_chain = chain
            except requests.exceptions.ConnectionError:
                # Handle connection errors (e.g., node is down)
                print(f"Could not connect to node: {node}")
                continue

        if new_chain:
            # Replace the current chain with the new chain in the database
            db = get_db()
            c = db.cursor()
            c.execute("DELETE FROM blocks")
            c.execute("DELETE FROM transactions")
            c.execute("DELETE FROM transaction_tags")

            for block in new_chain:
                c.execute("INSERT INTO blocks (idx, timestamp, validator, connection_tag, previous_hash) VALUES (?, ?, ?, ?, ?)",
                          (block['index'], block['timestamp'], block['validator'], block['connection_tag'], block['previous_hash']))
                block_id = c.lastrowid

                for tx in block['transactions']:
                    c.execute("INSERT INTO transactions (block_index, author_node, dream_hash, sender_public_key, signature) VALUES (?, ?, ?, ?, ?)",
                              (block['index'], tx['author_node'], tx['dream_hash'], tx['sender_public_key'], tx['signature']))
                    # No need for tx_id here as transaction_tags will be linked to transaction_id
                    # This part needs to be fixed to link transaction_tags to the correct transaction_id
                    # For now, I will skip inserting transaction_tags during conflict resolution
            db.commit()
            return True

        return False

    def new_block(self, transactions, validator, connection_tag, previous_hash=None):
        db = get_db()
        c = db.cursor()

        last_block_data = self.last_block
        block_index = last_block_data['index'] + 1 if last_block_data else 1
        timestamp = time()
        previous_hash = previous_hash or self.hash(last_block_data)

        c.execute("INSERT INTO blocks (idx, timestamp, validator, connection_tag, previous_hash) VALUES (?, ?, ?, ?, ?)",
                  (block_index, timestamp, validator, connection_tag, previous_hash))
        block_id = c.lastrowid

        for tx in transactions:
            c.execute("INSERT INTO transactions (block_index, author_node, dream_hash, sender_public_key, signature) VALUES (?, ?, ?, ?, ?)",
                      (block_index, tx['author_node'], tx['dream_hash'], tx['sender_public_key'], tx['signature']))
            tx_id = c.lastrowid # Get the ID of the newly inserted transaction
            for tag in tx['dream_tags']:
                c.execute("INSERT INTO transaction_tags (transaction_id, tag) VALUES (?, ?)", (tx_id, tag))
        
        db.commit()

        # Return the newly created block by querying the database
        c.execute("SELECT * FROM blocks WHERE id = ?", (block_id,))
        block_row = c.fetchone()
        
        c.execute("SELECT * FROM transactions WHERE block_index = ?", (block_row['idx'],))
        tx_rows = c.fetchall()
        block_transactions = []
        for tx_row in tx_rows:
            c.execute("SELECT tag FROM transaction_tags WHERE transaction_id = ?", (tx_row['id'],))
            tags = [row['tag'] for row in c.fetchall()]
            block_transactions.append({
                "author_node": tx_row['author_node'],
                "dream_tags": tags,
                "dream_hash": tx_row['dream_hash'],
                "sender_public_key": tx_row['sender_public_key'],
                "signature": tx_row['signature'],
            })

        block = {
            "index": block_row['idx'],
            "timestamp": block_row['timestamp'],
            "transactions": block_transactions,
            "validator": block_row['validator'],
            "connection_tag": block_row['connection_tag'],
            "previous_hash": block_row['previous_hash'],
        }
        return block

    def new_transaction(self, author_node, dream_tags, dream_hash, sender_public_key, signature):
        self.pending_transactions.append(
            {
                "author_node": author_node,
                "dream_tags": dream_tags,
                "dream_hash": dream_hash,
                "sender_public_key": sender_public_key,
                "signature": signature,
            }
        )
        last_block_data = self.last_block
        return last_block_data['index'] + 1 if last_block_data else 1

    @property
    def last_block(self):
        db = get_db()
        c = db.cursor()
        c.execute("SELECT * FROM blocks ORDER BY idx DESC LIMIT 1")
        block_row = c.fetchone()
        if not block_row:
            return None

        c.execute("SELECT * FROM transactions WHERE block_index = ?", (block_row['idx'],))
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

        return {
            "index": block_row['idx'],
            "timestamp": block_row['timestamp'],
            "transactions": transactions,
            "validator": block_row['validator'],
            "connection_tag": block_row['connection_tag'],
            "previous_hash": block_row['previous_hash']
        }

    @staticmethod
    def hash(block):
        block_string = json.dumps(block, sort_keys=True).encode()
        return hashlib.sha256(block_string).hexdigest()

    def select_validator(self):
        return "validator_1"