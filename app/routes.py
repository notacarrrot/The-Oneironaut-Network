import hashlib
from uuid import uuid4
from collections import Counter

import nltk
from flask import Blueprint, jsonify, request, render_template, current_app
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize

from .wallet import Wallet

main = Blueprint('main', __name__)

# Download NLTK data if not already present
try:
    stopwords.words("english")
except LookupError:
    nltk.download("stopwords")
try:
    nltk.data.find("tokenizers/punkt")
except LookupError:
    nltk.download("punkt")

node_identifier = str(uuid4()).replace("-", "")
wallet = Wallet()

@main.route('/', methods=['GET'])
def index():
    return render_template('index.html')

@main.route("/mine", methods=["GET"])
def mine():
    validator = current_app.blockchain.select_validator()
    if validator is None:
        return jsonify({"message": "No validators available to mine a new block"}), 500

    if not current_app.blockchain.current_transactions or len(current_app.blockchain.current_transactions) < 2:
        return jsonify({"message": "Not enough transactions to find a connection."}), 400

    all_tags = [tag for tx in current_app.blockchain.current_transactions for tag in tx["dream_tags"]]
    tag_counts = Counter(all_tags)
    
    connection_tag = None
    for tag, count in tag_counts.items():
        if count >= 2:
            connection_tag = tag
            break

    if connection_tag is None:
        return jsonify({"message": "No connection found in the current transaction pool."}), 400

    connected_transactions = [tx for tx in current_app.blockchain.current_transactions if connection_tag in tx["dream_tags"]]
    
    # Add reward transaction
    reward_hash = hashlib.sha256("reward_for_connection".encode()).hexdigest()
    current_app.blockchain.new_transaction(
        author_node="0",
        dream_tags=["reward"],
        dream_hash=reward_hash,
        sender_public_key="0",
        signature="0"
    )

    current_app.blockchain.current_transactions = connected_transactions

    last_block = current_app.blockchain.last_block
    previous_hash = current_app.blockchain.hash(last_block)
    block = current_app.blockchain.new_block(validator, connection_tag, previous_hash)

    response = {
        "message": "New Block Forged with Proof of Connection",
        "block": block
    }
    return jsonify(response), 200


@main.route("/transactions/new", methods=["POST"])
def new_transaction_endpoint():
    values = request.get_json()
    if not values or 'dream_text' not in values:
        return "Missing values", 400

    dream_text = values['dream_text']
    stop_words = set(stopwords.words("english"))
    word_tokens = word_tokenize(dream_text.lower())
    tags = [word for word in word_tokens if word.isalpha() and word not in stop_words]
    dream_hash = hashlib.sha256(dream_text.encode()).hexdigest()

    signature = wallet.sign(dream_hash)

    index = current_app.blockchain.new_transaction(
        author_node=node_identifier,
        dream_tags=tags,
        dream_hash=dream_hash,
        sender_public_key=wallet.public_key,
        signature=signature
    )

    response = {"message": f"Transaction will be added to Block {index}"}
    return jsonify(response), 201


@main.route("/chain", methods=["GET"])
def full_chain():
    response = {
        "chain": current_app.blockchain.chain,
        "length": len(current_app.blockchain.chain),
    }
    return jsonify(response), 200


@main.route('/nodes/register', methods=['POST'])
def register_nodes():
    values = request.get_json()
    nodes = values.get('nodes')
    if nodes is None:
        return "Error: Please supply a valid list of nodes", 400

    for node in nodes:
        current_app.blockchain.register_node(node)

    response = {
        'message': 'New nodes have been added',
        'total_nodes': list(current_app.blockchain.nodes),
    }
    return jsonify(response), 201


@main.route('/nodes/resolve', methods=['GET'])
def consensus():
    replaced = current_app.blockchain.resolve_conflicts()

    if replaced:
        response = {
            'message': 'Our chain was replaced',
            'new_chain': current_app.blockchain.chain
        }
    else:
        response = {
            'message': 'Our chain is authoritative',
            'chain': current_app.blockchain.chain
        }

    return jsonify(response), 200

@main.route('/api/graph_data', methods=['GET'])
def graph_data():
    nodes = []
    edges = []
    existing_nodes = set()

    for block in current_app.blockchain.chain:
        connection_tag = block.get('connection_tag')
        if not connection_tag or connection_tag == 'genesis_connection':
            continue

        if connection_tag not in existing_nodes:
            nodes.append({"id": connection_tag, "label": connection_tag})
            existing_nodes.add(connection_tag)

        for tx in block['transactions']:
            for tag in tx['dream_tags']:
                if tag != connection_tag:
                    if tag not in existing_nodes:
                        nodes.append({"id": tag, "label": tag})
                        existing_nodes.add(tag)
                    edges.append({"from": connection_tag, "to": tag})

    return jsonify({"nodes": nodes, "edges": edges})
