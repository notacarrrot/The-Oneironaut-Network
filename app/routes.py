import hashlib
from uuid import uuid4
from collections import Counter

import nltk
from flask import Blueprint, jsonify, request, render_template, redirect, url_for, current_app
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize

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

@main.route('/', methods=['GET'])
def index():
    return render_template('index.html', chain=current_app.blockchain.chain)

@main.route("/mine", methods=["GET"])
def mine():
    print("\n--- Mining a new block with Proof of Connection ---")
    validator = current_app.blockchain.select_validator()
    if validator is None:
        return jsonify({"message": "No validators available to mine a new block"}), 500

    # Find a connection in the transaction pool
    if not current_app.blockchain.current_transactions or len(current_app.blockchain.current_transactions) < 2:
        return redirect(url_for('main.index'))

    all_tags = [tag for tx in current_app.blockchain.current_transactions for tag in tx["dream_tags"]]
    tag_counts = Counter(all_tags)
    
    connection_tag = None
    for tag, count in tag_counts.items():
        if count >= 2:
            connection_tag = tag
            break

    if connection_tag is None:
        return redirect(url_for('main.index'))

    print(f"Found connection with tag: {connection_tag}")

    # Filter transactions that have the connection tag
    connected_transactions = [tx for tx in current_app.blockchain.current_transactions if connection_tag in tx["dream_tags"]]
    
    # Add reward transaction
    reward_transaction = {
        "author_node": "0",
        "dream_tags": ["reward"],
        "dream_hash": hashlib.sha256("reward_for_connection".encode()).hexdigest(),
    }
    connected_transactions.append(reward_transaction)

    # Update current transactions
    current_app.blockchain.current_transactions = connected_transactions

    last_block = current_app.blockchain.last_block
    previous_hash = current_app.blockchain.hash(last_block)
    block = current_app.blockchain.new_block(validator, connection_tag, previous_hash)

    print(f"New block forged: {block}")
    print("--- End of mining ---")
    return redirect(url_for('main.index'))


@main.route("/transactions/new", methods=["POST"])
def new_transaction_endpoint():
    print("\n--- Received new transaction ---")
    dream_text = request.form['dream_text']
    if not dream_text:
        return "Missing values", 400

    print(f"Dream Text: {dream_text}")

    # Extract tags from the dream text
    stop_words = set(stopwords.words("english"))
    word_tokens = word_tokenize(dream_text.lower())
    # Remove punctuation and stopwords
    tags = [
        word
        for word in word_tokens
        if word.isalpha() and word not in stop_words
    ]
    print(f"Extracted Tags: {tags}")

    dream_hash = hashlib.sha256(dream_text.encode()).hexdigest()
    print(f"Dream Hash: {dream_hash}")

    index = current_app.blockchain.new_transaction(
        author_node=node_identifier,
        dream_tags=tags,
        dream_hash=dream_hash,
    )

    print(f"Transaction will be added to Block {index}")
    print("--- End of transaction ---")
    return redirect(url_for('main.index'))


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
        print("Chain was replaced")
    else:
        print("Chain is authoritative")

    return redirect(url_for('main.index'))
