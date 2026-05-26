from datetime import datetime
from pathlib import Path
from threading import Lock
import json

from werkzeug.security import generate_password_hash, check_password_hash

DATA_DIR = Path(__file__).resolve().parent / '.runtime_data'
USERS_FILE = DATA_DIR / 'users.json'
PORTFOLIOS_FILE = DATA_DIR / 'portfolios.json'
TRANSACTIONS_FILE = DATA_DIR / 'transactions.json'
storage_lock = Lock()


class SimpleDB:
    def init_app(self, app):
        self.create_all()

    def create_all(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        _ensure_file(USERS_FILE, [])
        _ensure_file(PORTFOLIOS_FILE, {})
        _ensure_file(TRANSACTIONS_FILE, [])


db = SimpleDB()


class Record:
    def __init__(self, **entries):
        self.__dict__.update(entries)


class User:
    @staticmethod
    def create_user(username, email, password):
        username = (username or '').strip()
        email = (email or '').strip().lower()
        if not username or not email or not password:
            return None

        with storage_lock:
            users = _read_json(USERS_FILE, [])
            if any(user['username'] == username for user in users):
                return None
            if any(user['email'] == email for user in users):
                return None

            next_id = max((user.get('id', 0) for user in users), default=0) + 1
            record = {
                'id': next_id,
                'username': username,
                'email': email,
                'password': generate_password_hash(password),
                'balance': 10000.0
            }
            users.append(record)
            _write_json(USERS_FILE, users)
            return Record(**record)

    @staticmethod
    def find_user_by_username(username):
        username = (username or '').strip()
        with storage_lock:
            for user in _read_json(USERS_FILE, []):
                if user['username'] == username:
                    return Record(**user)
        return None

    @staticmethod
    def find_user_by_email(email):
        email = (email or '').strip().lower()
        with storage_lock:
            for user in _read_json(USERS_FILE, []):
                if user['email'] == email:
                    return Record(**user)
        return None

    @staticmethod
    def check_password(user, password):
        return check_password_hash(user.password, password)

    @staticmethod
    def update_balance(username, amount):
        username = (username or '').strip()
        with storage_lock:
            users = _read_json(USERS_FILE, [])
            for user in users:
                if user['username'] == username:
                    user['balance'] = float(user.get('balance', 0.0)) + float(amount)
                    _write_json(USERS_FILE, users)
                    return Record(**user)
        return None

    @staticmethod
    def update_password_by_email(email, new_password):
        email = (email or '').strip().lower()
        if not email or not new_password:
            return None

        with storage_lock:
            users = _read_json(USERS_FILE, [])
            for user in users:
                if user['email'] == email:
                    user['password'] = generate_password_hash(new_password)
                    _write_json(USERS_FILE, users)
                    return Record(**user)
        return None


class Portfolio:
    @staticmethod
    def get_portfolio(user_id):
        user_key = str(user_id)
        with storage_lock:
            portfolios = _read_json(PORTFOLIOS_FILE, {})
            stocks = portfolios.get(user_key, {})
            if user_key not in portfolios:
                portfolios[user_key] = {}
                _write_json(PORTFOLIOS_FILE, portfolios)
            return {'user_id': user_id, 'stocks': stocks}

    @staticmethod
    def update_portfolio(user_id, stocks):
        user_key = str(user_id)
        with storage_lock:
            portfolios = _read_json(PORTFOLIOS_FILE, {})
            portfolios[user_key] = stocks or {}
            _write_json(PORTFOLIOS_FILE, portfolios)


class Transaction:
    @staticmethod
    def add_transaction(user_id, symbol, quantity, price, type_):
        with storage_lock:
            transactions = _read_json(TRANSACTIONS_FILE, [])
            next_id = max((tx.get('id', 0) for tx in transactions), default=0) + 1
            transactions.append({
                'id': next_id,
                'user_id': str(user_id),
                'symbol': symbol,
                'quantity': int(quantity),
                'price': float(price),
                'action': type_,
                'timestamp': datetime.utcnow().isoformat()
            })
            _write_json(TRANSACTIONS_FILE, transactions)

    @staticmethod
    def get_transactions(user_id):
        user_key = str(user_id)
        with storage_lock:
            transactions = [
                tx for tx in _read_json(TRANSACTIONS_FILE, [])
                if tx.get('user_id') == user_key
            ]
        transactions.sort(key=lambda tx: tx.get('timestamp', ''), reverse=True)
        return [
            {
                'symbol': tx.get('symbol', ''),
                'quantity': int(tx.get('quantity', 0)),
                'price': float(tx.get('price', 0.0)),
                'action': tx.get('action', ''),
                'timestamp': tx.get('timestamp', '')
            }
            for tx in transactions
        ]


def _ensure_file(path, default_value):
    if not path.exists():
        path.write_text(json.dumps(default_value, indent=2), encoding='utf-8')


def _read_json(path, default_value):
    if not path.exists():
        return default_value
    content = path.read_text(encoding='utf-8').strip()
    if not content:
        return default_value
    return json.loads(content)


def _write_json(path, data):
    path.write_text(json.dumps(data, indent=2), encoding='utf-8')
