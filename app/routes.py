import hashlib
import json
from uuid import uuid4
from collections import Counter

import nltk
from flask import Blueprint, jsonify, request, render_template, current_app, g
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize

from .wallet import Wallet
from .db import get_db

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

@main.route('/', methods=['GET'])
def index():
    return render_template('index.html')

@main.route("/mine", methods=["GET"])
def mine():
    validator = current_app.blockchain.select_validator()
    if validator is None:
        return jsonify({"message": "No validators available to mine a new block"}), 500

    # Get pending transactions from in-memory list
    pending_transactions = current_app.blockchain.pending_transactions

    if not pending_transactions or len(pending_transactions) < 2:
        return jsonify({"message": "Not enough transactions to find a connection."}), 400

    all_tags = [tag for tx in pending_transactions for tag in tx["dream_tags"]]
    tag_counts = Counter(all_tags)
    
    connection_tag = None
    for tag, count in tag_counts.items():
        if count >= 2:
            connection_tag = tag
            break

    if connection_tag is None:
        return jsonify({"message": "No connection found in the current transaction pool."}), 400

    connected_transactions = [tx for tx in pending_transactions if connection_tag in tx["dream_tags"]]
    
    # Add reward transaction
    reward_hash = hashlib.sha256("reward_for_connection".encode()).hexdigest()
    connected_transactions.append({
        "author_node": "0",
        "dream_tags": ["reward"],
        "dream_hash": reward_hash,
        "sender_public_key": "0",
        "signature": "0"
    })

    block = current_app.blockchain.new_block(connected_transactions, validator, connection_tag)

    # Clear pending transactions from in-memory list
    current_app.blockchain.pending_transactions = []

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

    # Generate wallet and sign transaction
    node_wallet = Wallet()
    signature = node_wallet.sign(dream_hash)

    index = current_app.blockchain.new_transaction(
        author_node=str(uuid4()).replace("-", ""), # Use a new UUID for each transaction for simplicity
        dream_tags=tags,
        dream_hash=dream_hash,
        sender_public_key=node_wallet.public_key,
        signature=signature
    )

    response = {"message": f"Transaction will be added to Block {index}"}
    return jsonify(response), 201


@main.route("/chain", methods=["GET"])
def full_chain():
    db = get_db()
    c = db.cursor()
    c.execute("SELECT * FROM blocks ORDER BY idx ASC")
    blocks = c.fetchall()
    chain = []
    for block_row in blocks:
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
        chain.append({
            "index": block_row['idx'],
            "timestamp": block_row['timestamp'],
            "transactions": transactions,
            "validator": block_row['validator'],
            "connection_tag": block_row['connection_tag'],
            "previous_hash": block_row['previous_hash']
        })

    response = {
        "chain": chain,
        "length": len(chain),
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

    db = get_db()
    c = db.cursor()
    c.execute("SELECT * FROM blocks ORDER BY idx ASC")
    blocks = c.fetchall()
    chain = []
    for block_row in blocks:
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
        chain.append({
            "index": block_row['idx'],
            "timestamp": block_row['timestamp'],
            "transactions": transactions,
            "validator": block_row['validator'],
            "connection_tag": block_row['connection_tag'],
            "previous_hash": block_row['previous_hash']
        })

    if replaced:
        response = {
            'message': 'Our chain was replaced',
            'new_chain': chain
        }
    else:
        response = {
            'message': 'Our chain is authoritative',
            'chain': chain
        }

    return jsonify(response), 200

@main.route('/api/graph_data', methods=['GET'])
def graph_data():
    db = get_db()
    c = db.cursor()
    c.execute("SELECT * FROM blocks ORDER BY idx ASC")
    blocks = c.fetchall()
    chain = []
    for block_row in blocks:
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
        chain.append({
            "index": block_row['idx'],
            "timestamp": block_row['timestamp'],
            "transactions": transactions,
            "validator": block_row['validator'],
            "connection_tag": block_row['connection_tag'],
            "previous_hash": block_row['previous_hash']
        })

    nodes = []
    edges = []
    existing_nodes = set()

    for block in chain:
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