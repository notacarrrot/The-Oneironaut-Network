CREATE TABLE IF NOT EXISTS blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    idx INTEGER NOT NULL,
    timestamp REAL NOT NULL,
    validator TEXT NOT NULL,
    connection_tag TEXT NOT NULL,
    previous_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    block_id INTEGER NOT NULL,
    author_node TEXT NOT NULL,
    dream_hash TEXT NOT NULL,
    sender_public_key TEXT NOT NULL,
    signature TEXT NOT NULL,
    FOREIGN KEY (block_id) REFERENCES blocks (id)
);
CREATE TABLE IF NOT EXISTS transaction_tags (
    transaction_id INTEGER NOT NULL,
    tag TEXT NOT NULL,
    FOREIGN KEY (transaction_id) REFERENCES transactions (id)
);
CREATE TABLE IF NOT EXISTS nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    address TEXT NOT NULL UNIQUE
);
