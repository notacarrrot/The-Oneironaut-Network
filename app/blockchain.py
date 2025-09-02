import hashlib
import json
from time import time
from urllib.parse import urlparse
import requests

class Blockchain(object):
    def __init__(self):
        self.current_transactions = []
        self.chain = []
        self.nodes = set()
        self.stakes = {}

        # Create the genesis block
        self.new_block(previous_hash="1", validator="genesis_validator", connection_tag="genesis_connection")

    def register_node(self, address):
        parsed_url = urlparse(address)
        self.nodes.add(parsed_url.netloc)

    def valid_chain(self, chain):
        last_block = chain[0]
        current_index = 1

        while current_index < len(chain):
            block = chain[current_index]
            # Check that the hash of the block is correct
            if block["previous_hash"] != self.hash(last_block):
                return False

            last_block = block
            current_index += 1

        return True

    def resolve_conflicts(self):
        neighbours = self.nodes
        new_chain = None

        max_length = len(self.chain)

        for node in neighbours:
            response = requests.get(f"http://{node}/chain")

            if response.status_code == 200:
                length = response.json()["length"]
                chain = response.json()["chain"]

                if length > max_length and self.valid_chain(chain):
                    max_length = length
                    new_chain = chain

        if new_chain:
            self.chain = new_chain
            return True

        return False

    def new_block(self, validator, connection_tag, previous_hash=None):
        block = {
            "index": len(self.chain) + 1,
            "timestamp": time(),
            "transactions": self.current_transactions,
            "validator": validator,
            "connection_tag": connection_tag,
            "previous_hash": previous_hash or self.hash(self.chain[-1]),
        }
        print(f"Adding new block: {json.dumps(block, indent=4)}")
        self.current_transactions = []
        self.chain.append(block)
        return block

    def new_transaction(self, author_node, dream_tags, dream_hash):
        self.current_transactions.append(
            {
                "author_node": author_node,
                "dream_tags": dream_tags,
                "dream_hash": dream_hash,
            }
        )
        return self.last_block["index"] + 1

    @property
    def last_block(self):
        return self.chain[-1]

    @staticmethod
    def hash(block):
        block_string = json.dumps(block, sort_keys=True).encode()
        return hashlib.sha256(block_string).hexdigest()

    def select_validator(self):
        if not self.stakes:
            return None
        validator_node = max(self.stakes, key=self.stakes.get)
        return validator_node
