from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, jsonify
from flask_socketio import SocketIO, emit
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from models import db, User as UserModel, Portfolio, Transaction
from config import Config
import yfinance as yf
import threading
import time
import os
import re
import math
import statistics
from threading import Lock
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from datetime import UTC, datetime, timedelta

app = Flask(__name__, static_folder='.', template_folder='templates')
app.config.from_object(Config)
db.init_app(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

def utc_now():
    return datetime.now(UTC)

FEATURED_WATCHLIST_SYMBOLS = ['AAPL', 'GOOGL', 'MSFT', 'TSLA', 'NVDA', 'RELIANCE.NS']
MARKET_SYMBOLS = {
    'NIFTY': '^NSEI',
    'BANKNIFTY': '^NSEBANK',
    'SENSEX': '^BSESN'
}
TRADE_SYMBOL_ALIASES = {
    'NIFTY': '^NSEI',
    'BANKNIFTY': '^NSEBANK',
    'SENSEX': '^BSESN'
}
STOCK_UNIVERSE = [
    {'symbol': 'AAPL', 'name': 'Apple Inc.', 'exchange': 'NASDAQ'},
    {'symbol': 'MSFT', 'name': 'Microsoft Corp.', 'exchange': 'NASDAQ'},
    {'symbol': 'GOOGL', 'name': 'Alphabet Inc.', 'exchange': 'NASDAQ'},
    {'symbol': 'AMZN', 'name': 'Amazon.com Inc.', 'exchange': 'NASDAQ'},
    {'symbol': 'META', 'name': 'Meta Platforms', 'exchange': 'NASDAQ'},
    {'symbol': 'NVDA', 'name': 'NVIDIA Corp.', 'exchange': 'NASDAQ'},
    {'symbol': 'TSLA', 'name': 'Tesla Inc.', 'exchange': 'NASDAQ'},
    {'symbol': 'NFLX', 'name': 'Netflix Inc.', 'exchange': 'NASDAQ'},
    {'symbol': 'AMD', 'name': 'Advanced Micro Devices', 'exchange': 'NASDAQ'},
    {'symbol': 'INTC', 'name': 'Intel Corp.', 'exchange': 'NASDAQ'},
    {'symbol': 'ORCL', 'name': 'Oracle Corp.', 'exchange': 'NYSE'},
    {'symbol': 'IBM', 'name': 'IBM', 'exchange': 'NYSE'},
    {'symbol': 'CRM', 'name': 'Salesforce Inc.', 'exchange': 'NYSE'},
    {'symbol': 'ADBE', 'name': 'Adobe Inc.', 'exchange': 'NASDAQ'},
    {'symbol': 'PYPL', 'name': 'PayPal Holdings', 'exchange': 'NASDAQ'},
    {'symbol': 'UBER', 'name': 'Uber Technologies', 'exchange': 'NYSE'},
    {'symbol': 'SHOP', 'name': 'Shopify Inc.', 'exchange': 'NYSE'},
    {'symbol': 'JPM', 'name': 'JPMorgan Chase', 'exchange': 'NYSE'},
    {'symbol': 'BAC', 'name': 'Bank of America', 'exchange': 'NYSE'},
    {'symbol': 'GS', 'name': 'Goldman Sachs', 'exchange': 'NYSE'},
    {'symbol': 'WFC', 'name': 'Wells Fargo', 'exchange': 'NYSE'},
    {'symbol': 'V', 'name': 'Visa Inc.', 'exchange': 'NYSE'},
    {'symbol': 'MA', 'name': 'Mastercard Inc.', 'exchange': 'NYSE'},
    {'symbol': 'KO', 'name': 'Coca-Cola Co.', 'exchange': 'NYSE'},
    {'symbol': 'PEP', 'name': 'PepsiCo Inc.', 'exchange': 'NASDAQ'},
    {'symbol': 'MCD', 'name': 'McDonald\'s Corp.', 'exchange': 'NYSE'},
    {'symbol': 'DIS', 'name': 'Walt Disney Co.', 'exchange': 'NYSE'},
    {'symbol': 'NKE', 'name': 'Nike Inc.', 'exchange': 'NYSE'},
    {'symbol': 'PFE', 'name': 'Pfizer Inc.', 'exchange': 'NYSE'},
    {'symbol': 'JNJ', 'name': 'Johnson & Johnson', 'exchange': 'NYSE'},
    {'symbol': 'MRK', 'name': 'Merck & Co.', 'exchange': 'NYSE'},
    {'symbol': 'XOM', 'name': 'Exxon Mobil', 'exchange': 'NYSE'},
    {'symbol': 'CVX', 'name': 'Chevron Corp.', 'exchange': 'NYSE'},
    {'symbol': 'BA', 'name': 'Boeing Co.', 'exchange': 'NYSE'},
    {'symbol': 'CAT', 'name': 'Caterpillar Inc.', 'exchange': 'NYSE'},
    {'symbol': 'GE', 'name': 'GE Aerospace', 'exchange': 'NYSE'},
    {'symbol': 'WMT', 'name': 'Walmart Inc.', 'exchange': 'NYSE'},
    {'symbol': 'COST', 'name': 'Costco Wholesale', 'exchange': 'NASDAQ'},
    {'symbol': 'TCS.NS', 'name': 'Tata Consultancy Services', 'exchange': 'NSE'},
    {'symbol': 'INFY.NS', 'name': 'Infosys Ltd.', 'exchange': 'NSE'},
    {'symbol': 'RELIANCE.NS', 'name': 'Reliance Industries', 'exchange': 'NSE'},
    {'symbol': 'HDFCBANK.NS', 'name': 'HDFC Bank', 'exchange': 'NSE'},
    {'symbol': 'ICICIBANK.NS', 'name': 'ICICI Bank', 'exchange': 'NSE'},
    {'symbol': 'SBIN.NS', 'name': 'State Bank of India', 'exchange': 'NSE'},
    {'symbol': 'LT.NS', 'name': 'Larsen & Toubro', 'exchange': 'NSE'},
    {'symbol': 'ITC.NS', 'name': 'ITC Ltd.', 'exchange': 'NSE'},
    {'symbol': 'HINDUNILVR.NS', 'name': 'Hindustan Unilever', 'exchange': 'NSE'},
    {'symbol': 'BHARTIARTL.NS', 'name': 'Bharti Airtel', 'exchange': 'NSE'},
    {'symbol': 'ASIANPAINT.NS', 'name': 'Asian Paints', 'exchange': 'NSE'},
    {'symbol': 'MARUTI.NS', 'name': 'Maruti Suzuki', 'exchange': 'NSE'},
    {'symbol': 'TATAMOTORS.NS', 'name': 'Tata Motors', 'exchange': 'NSE'},
    {'symbol': 'TATASTEEL.NS', 'name': 'Tata Steel', 'exchange': 'NSE'},
    {'symbol': 'AXISBANK.NS', 'name': 'Axis Bank', 'exchange': 'NSE'},
    {'symbol': 'BAJFINANCE.NS', 'name': 'Bajaj Finance', 'exchange': 'NSE'},
    {'symbol': 'SUNPHARMA.NS', 'name': 'Sun Pharma', 'exchange': 'NSE'},
    {'symbol': 'WIPRO.NS', 'name': 'Wipro Ltd.', 'exchange': 'NSE'},
    {'symbol': 'HCLTECH.NS', 'name': 'HCL Technologies', 'exchange': 'NSE'},
    {'symbol': 'KOTAKBANK.NS', 'name': 'Kotak Mahindra Bank', 'exchange': 'NSE'},
    {'symbol': 'ULTRACEMCO.NS', 'name': 'UltraTech Cement', 'exchange': 'NSE'},
    {'symbol': 'POWERGRID.NS', 'name': 'Power Grid Corp.', 'exchange': 'NSE'}
]
STOCK_UNIVERSE_LOOKUP = {entry['symbol']: entry for entry in STOCK_UNIVERSE}
STOCK_SEARCH_ALIASES = {
    'GOOGL': ['google'],
    'META': ['facebook'],
    'MSFT': ['microsoft'],
    'AAPL': ['apple'],
    'AMZN': ['amazon'],
    'NVDA': ['nvidia'],
    'TSLA': ['tesla'],
    'RELIANCE.NS': ['reliance'],
    'TCS.NS': ['tcs', 'tata consultancy'],
    'INFY.NS': ['infosys']
}
DEFAULT_PRICES = {
    'AAPL': 150.0,
    'GOOGL': 2800.0,
    'MSFT': 300.0,
    'TSLA': 240.0,
    'NVDA': 880.0,
    'AMZN': 180.0,
    'META': 480.0,
    'RELIANCE.NS': 2950.0,
    'TCS.NS': 4100.0,
    'INFY.NS': 1600.0,
    'HDFCBANK.NS': 1500.0,
    '^NSEI': 22040.20,
    '^NSEBANK': 45213.50,
    '^BSESN': 73100.70
}
quote_cache = {}
market_cache = {}
history_cache = {}
risk_cache = {}
simulated_price_state = {}
quote_cache_lock = Lock()
stock_thread_lock = Lock()
stock_thread_started = False
QUOTE_TTL_SECONDS = 30
MARKET_TTL_SECONDS = 60
HISTORY_TTL_SECONDS = 300
RISK_TTL_SECONDS = 120
FAIL_COOLDOWN_SECONDS = 180

@app.route('/style.css')
def style():
    return send_from_directory('.', 'style.css')

@app.route('/script.js')
def script():
    return send_from_directory('.', 'script.js')

class User(UserMixin):
    def __init__(self, user_data):
        self.id = user_data.username
        self.username = user_data.username

@login_manager.user_loader
def load_user(user_id):
    user_data = UserModel.find_user_by_username(user_id)
    if user_data:
        return User(user_data)
    return None

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('register'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        if UserModel.find_user_by_username(username):
            flash('Username already exists')
            return redirect(url_for('register'))
        if UserModel.find_user_by_email(email):
            flash('Email already registered')
            return redirect(url_for('register'))

        created_user = UserModel.create_user(username, email, password)
        if not created_user:
            flash('Registration failed: duplicate username or email')
            return redirect(url_for('register'))

        flash('Registration successful! Please login.')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user_data = UserModel.find_user_by_username(username)
        if user_data and UserModel.check_password(user_data, password):
            user = User(user_data)
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Invalid credentials')
        return redirect(url_for('login'))
    return render_template('login_fixed.html')

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    verified_email = ''

    if request.method == 'POST':
        stage = (request.form.get('stage') or 'lookup').strip().lower()
        email = (request.form.get('email') or '').strip().lower()

        if not email:
            flash('Email is required')
            return render_template('forgot_password.html', verified_email=verified_email)

        user_data = UserModel.find_user_by_email(email)
        if not user_data:
            flash('No account found with that email address')
            return render_template('forgot_password.html', verified_email=verified_email, entered_email=email)

        if stage == 'reset':
            password = request.form.get('password', '')
            confirm_password = request.form.get('confirm_password', '')

            if not password:
                flash('New password is required')
                return render_template('forgot_password.html', verified_email=email, entered_email=email)

            if password != confirm_password:
                flash('Passwords do not match')
                return render_template('forgot_password.html', verified_email=email, entered_email=email)

            UserModel.update_password_by_email(email, password)
            flash('Password updated successfully. Please login with your new password.')
            return redirect(url_for('login'))

        verified_email = email
        flash(f'Account found for {user_data.email}. Enter a new password to continue.')
        return render_template('forgot_password.html', verified_email=verified_email, entered_email=email)

    return render_template('forgot_password.html', verified_email=verified_email)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard_live.html')

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html')

@app.route('/api/portfolio')
@login_required
def api_portfolio():
    portfolio = Portfolio.get_portfolio(current_user.id)
    stocks = portfolio.get('stocks', {})
    return jsonify(list(stocks.items()))

@app.route('/api/transactions')
@login_required
def api_transactions():
    transactions = Transaction.get_transactions(current_user.id)
    return jsonify(transactions)

@app.route('/api/dashboard-data')
@login_required
def api_dashboard_data():
    portfolio = Portfolio.get_portfolio(current_user.id)
    transactions = Transaction.get_transactions(current_user.id)
    watchlist = [
        build_watchlist_entry(symbol)
        for symbol in FEATURED_WATCHLIST_SYMBOLS
    ]
    return jsonify({
        'portfolio': list(portfolio.get('stocks', {}).items()),
        'transactions': transactions,
        'watchlist': watchlist,
        'markets': get_market_overview()
    })

@app.route('/api/watchlist')
@login_required
def api_watchlist():
    return jsonify([
        build_watchlist_entry(symbol)
        for symbol in FEATURED_WATCHLIST_SYMBOLS
    ])

@app.route('/api/market-overview')
@login_required
def api_market_overview():
    return jsonify(get_market_overview())

@app.route('/api/market-board')
@login_required
def api_market_board():
    query = (request.args.get('query') or '').strip().lower()
    offset = max(int(request.args.get('offset', 0) or 0), 0)
    limit = min(max(int(request.args.get('limit', 24) or 24), 1), 60)
    symbols = [symbol.strip().upper() for symbol in (request.args.get('symbols') or '').split(',') if symbol.strip()]

    if symbols:
        selected_symbols = []
        seen = set()
        for symbol in symbols:
            if symbol in seen:
                continue
            selected_symbols.append(symbol)
            seen.add(symbol)
        total = len(selected_symbols)
        selected_symbols = selected_symbols[offset:offset + limit]
    else:
        filtered = [
            entry for entry in STOCK_UNIVERSE
            if entry_matches_query(entry, query)
        ]
        total = len(filtered)
        selected_symbols = [entry['symbol'] for entry in filtered[offset:offset + limit]]

    items = [fetch_stock_snapshot(symbol, fast_mode=True) for symbol in selected_symbols]
    return jsonify({
        'items': items,
        'offset': offset,
        'limit': limit,
        'total': total,
        'has_more': offset + len(items) < total
    })

@app.route('/api/profile')
@login_required
def api_profile():
    user_data = UserModel.find_user_by_username(current_user.username)
    return jsonify({
        'username': user_data.username,
        'email': user_data.email,
        'balance': user_data.balance
    })

@app.route('/api/deposit', methods=['POST'])
@login_required
def api_deposit():
    data = request.get_json() or {}
    amount = float(data.get('amount', 0))
    method = data.get('method', '')
    details = data.get('details', {})
    if amount <= 0:
        return jsonify({'success': False, 'error': 'Invalid amount'}), 400
    if method not in ['UPI', 'Google Pay', 'PhonePe', 'Paytm', 'Credit Card', 'Debit Card']:
        return jsonify({'success': False, 'error': 'Invalid method'}), 400

    validation_error = validate_payment_details(method, details)
    if validation_error:
        return jsonify({'success': False, 'error': validation_error}), 400

    UserModel.update_balance(current_user.username, amount)
    return jsonify({
        'success': True,
        'balance': UserModel.find_user_by_username(current_user.username).balance,
        'message': build_payment_message(method, details, amount)
    })

def validate_payment_details(method, details):
    if method in ['UPI', 'Google Pay', 'PhonePe', 'Paytm']:
        upi_id = (details.get('upi_id') or '').strip()
        if not upi_id:
            return 'UPI ID is required'
        if not re.fullmatch(r'[A-Za-z0-9.\-_]{2,}@[A-Za-z]{2,}', upi_id):
            return 'Enter a valid UPI ID'
        return None

    cardholder = (details.get('cardholder_name') or '').strip()
    card_number = re.sub(r'\D', '', details.get('card_number', ''))
    expiry = (details.get('expiry_date') or '').strip()
    cvv = (details.get('cvv') or '').strip()

    if not cardholder:
        return 'Cardholder name is required'
    if len(card_number) not in (16, 19):
        return 'Enter a valid card number'
    if not re.fullmatch(r'(0[1-9]|1[0-2])\/\d{2}', expiry):
        return 'Expiry date must be in MM/YY format'
    if not re.fullmatch(r'\d{3,4}', cvv):
        return 'Enter a valid CVV'
    return None

def build_payment_message(method, details, amount):
    if method in ['UPI', 'Google Pay', 'PhonePe', 'Paytm']:
        return f'Added ${amount:.2f} using {method} ({details.get("upi_id", "")})'

    card_number = re.sub(r'\D', '', details.get('card_number', ''))
    last4 = card_number[-4:] if card_number else '0000'
    return f'Added ${amount:.2f} using {method} ending in {last4}'

@app.route('/api/trade', methods=['POST'])
@login_required
def api_trade():
    data = request.get_json(silent=True) or {}
    symbol = (data.get('symbol') or '').strip().upper()
    action = (data.get('action') or '').strip().lower()

    try:
        quantity = int(data.get('quantity', 0))
    except (TypeError, ValueError):
        quantity = 0

    if not symbol:
        return jsonify({'error': 'Stock symbol is required'}), 400
    if quantity <= 0:
        return jsonify({'error': 'Quantity must be at least 1'}), 400
    if action == 'buy':
        return buy_logic(symbol, quantity)
    elif action == 'sell':
        return sell_logic(symbol, quantity)
    return jsonify({'error': 'Invalid action'}), 400

def buy_logic(symbol, quantity):
    symbol = symbol.upper()
    market_symbol = TRADE_SYMBOL_ALIASES.get(symbol, symbol)
    price = get_live_price(market_symbol, DEFAULT_PRICES.get(market_symbol, DEFAULT_PRICES.get(symbol, 100.0)))
    total = price * quantity
    user_data = UserModel.find_user_by_username(current_user.username)
    if user_data.balance < total:
        return jsonify({'error': 'Insufficient balance'}), 400
    UserModel.update_balance(current_user.username, -total)
    portfolio = Portfolio.get_portfolio(current_user.id)
    stocks = portfolio.get('stocks', {})
    stocks[symbol] = stocks.get(symbol, 0) + quantity
    Portfolio.update_portfolio(current_user.id, stocks)
    Transaction.add_transaction(current_user.id, symbol, quantity, price, 'buy')
    return jsonify({
        'message': 'Buy successful',
        'symbol': symbol,
        'action': 'buy',
        'quantity': quantity,
        'price': round(price, 2),
        'total': round(total, 2),
        'balance_change': round(-total, 2),
        'balance_effect': 'debited'
    })

def sell_logic(symbol, quantity):
    symbol = symbol.upper()
    market_symbol = TRADE_SYMBOL_ALIASES.get(symbol, symbol)
    portfolio = Portfolio.get_portfolio(current_user.id)
    stocks = portfolio.get('stocks', {})
    if stocks.get(symbol, 0) < quantity:
        return jsonify({'error': 'Insufficient stocks'}), 400
    price = get_live_price(market_symbol, DEFAULT_PRICES.get(market_symbol, DEFAULT_PRICES.get(symbol, 100.0)))
    total = price * quantity
    UserModel.update_balance(current_user.username, total)
    stocks[symbol] -= quantity
    if stocks[symbol] == 0:
        del stocks[symbol]
    Portfolio.update_portfolio(current_user.id, stocks)
    Transaction.add_transaction(current_user.id, symbol, quantity, price, 'sell')
    return jsonify({
        'message': 'Sell successful',
        'symbol': symbol,
        'action': 'sell',
        'quantity': quantity,
        'price': round(price, 2),
        'total': round(total, 2),
        'balance_change': round(total, 2),
        'balance_effect': 'credited'
    })

@app.route('/api/stock')
def api_stock():
    symbol = request.args.get('symbol', '')
    if not symbol:
        return {'error': 'symbol parameter required'}, 400
    symbol = symbol.upper()
    market_symbol = TRADE_SYMBOL_ALIASES.get(symbol, symbol)
    fallback_price = DEFAULT_PRICES.get(market_symbol, DEFAULT_PRICES.get(symbol, 100.0))
    price = get_live_price(market_symbol, fallback_price)
    return {
        'symbol': symbol,
        'price': round(float(price), 2)
    }

@app.route('/api/stock-history')
def api_stock_history():
    symbol = request.args.get('symbol', '').upper()
    period = request.args.get('period', '1mo')
    interval_map = {
        '1d': '5m',
        '5d': '30m',
        '1mo': '1h',
        '3mo': '1d',
        '6mo': '1d',
        '1y': '1d',
        '5y': '1wk'
    }
    if not symbol:
        return {'error': 'symbol parameter required'}, 400
    if period not in interval_map:
        return {'error': 'invalid period'}, 400

    interval = interval_map.get(period, '1d')
    cache_key = f'{symbol}:{period}'
    cached_history = get_cached_entry(history_cache, cache_key, HISTORY_TTL_SECONDS)
    if cached_history is not None:
        history = apply_live_price_to_history(symbol, cached_history)
        risk = build_risk_profile(symbol, history_points=history)
        return {
            'symbol': symbol,
            'data': history,
            'risk': risk,
            'prediction': build_prediction_candles(symbol, history, risk, period)
        }

    if is_in_cooldown(history_cache, cache_key):
        history = apply_live_price_to_history(symbol, build_fallback_history(symbol, period))
        risk = build_risk_profile(symbol, history_points=history)
        return {
            'symbol': symbol,
            'data': history,
            'risk': risk,
            'prediction': build_prediction_candles(symbol, history, risk, period)
        }

    try:
        with suppress_yfinance_noise():
            ticker = yf.Ticker(symbol)
            df = ticker.history(period=period, interval=interval)

        if df.empty:
            history = apply_live_price_to_history(symbol, build_fallback_history(symbol, period))
            set_cache_failure(history_cache, cache_key, history)
            risk = build_risk_profile(symbol, history_points=history)
            return {
                'symbol': symbol,
                'data': history,
                'risk': risk,
                'prediction': build_prediction_candles(symbol, history, risk, period)
            }

        data = []
        for idx, row in df.iterrows():
            data.append({
                'datetime': idx.strftime('%Y-%m-%d %H:%M:%S'),
                'open': float(row['Open']),
                'high': float(row['High']),
                'low': float(row['Low']),
                'close': float(row['Close'])
            })

        data = apply_live_price_to_history(symbol, data)
        set_cache_success(history_cache, cache_key, data)
        risk = build_risk_profile(symbol, history_points=data)
        return {
            'symbol': symbol,
            'data': data,
            'risk': risk,
            'prediction': build_prediction_candles(symbol, data, risk, period)
        }
    except Exception:
        history = apply_live_price_to_history(symbol, build_fallback_history(symbol, period))
        set_cache_failure(history_cache, cache_key, history)
        risk = build_risk_profile(symbol, history_points=history)
        return {
            'symbol': symbol,
            'data': history,
            'risk': risk,
            'prediction': build_prediction_candles(symbol, history, risk, period)
        }

def fetch_last_price(symbol):
    try:
        with suppress_yfinance_noise():
            ticker = yf.Ticker(symbol)
            fast_info = getattr(ticker, 'fast_info', None)
            if fast_info:
                for key in ('lastPrice', 'regularMarketPrice', 'previousClose'):
                    value = fast_info.get(key)
                    if value is not None:
                        return float(value)

            df = ticker.history(period='1d', interval='1m')
            if df.empty:
                df = ticker.history(period='5d', interval='1d')
            if df.empty:
                return None
            return float(df['Close'].dropna().iloc[-1])
    except Exception:
        return None

def get_live_price(symbol, fallback=0.0, allow_network=True):
    cached_entry = get_cached_entry(quote_cache, symbol, QUOTE_TTL_SECONDS)
    if cached_entry is not None:
        return float(apply_simulated_tick(symbol, float(cached_entry)))

    if is_in_cooldown(quote_cache, symbol):
        return float(apply_simulated_tick(symbol, float(get_cached_value(quote_cache, symbol, fallback))))

    if not allow_network:
        simulated_price = apply_simulated_tick(symbol, float(get_cached_value(quote_cache, symbol, fallback)))
        set_cache_success(quote_cache, symbol, simulated_price)
        return float(simulated_price)

    price = fetch_last_price(symbol)
    if price is not None:
        set_cache_success(quote_cache, symbol, price)
        seed_simulated_price(symbol, float(price))
        return float(apply_simulated_tick(symbol, float(price)))

    simulated_price = apply_simulated_tick(symbol, float(get_cached_value(quote_cache, symbol, fallback)))
    set_cache_failure(quote_cache, symbol, simulated_price)
    return float(simulated_price)

def seed_simulated_price(symbol, price):
    with quote_cache_lock:
        simulated_price_state[symbol] = {
            'price': float(price),
            'timestamp': utc_now()
        }

def apply_simulated_tick(symbol, anchor_price):
    now = utc_now()
    with quote_cache_lock:
        state = simulated_price_state.get(symbol)
        if not state:
            state = {
                'price': float(anchor_price),
                'timestamp': now
            }

        elapsed_seconds = max((now - state['timestamp']).total_seconds(), 1.0)
        base_price = max(float(state['price']), 0.01)
        symbol_bias = (sum(ord(char) for char in symbol) % 11) - 5
        wave = math.sin(now.timestamp() / 37.0 + len(symbol)) * 0.0016
        drift = (symbol_bias / 100000.0) * min(elapsed_seconds / 10.0, 2.0)
        shock = math.cos(now.timestamp() / 19.0 + symbol_bias) * 0.0009
        next_price = max(base_price * (1 + wave + drift + shock), 0.01)

        if abs(next_price - anchor_price) / max(anchor_price, 1.0) > 0.08:
            next_price = (next_price * 0.55) + (float(anchor_price) * 0.45)

        state = {
            'price': round(next_price, 2),
            'timestamp': now
        }
        simulated_price_state[symbol] = state
        return state['price']

def build_fallback_risk(symbol, price=None):
    fallback_price = float(price if price is not None else DEFAULT_PRICES.get(symbol, 100.0))
    confidence = 0.34
    return {
        'symbol': symbol,
        'score': 50,
        'label': 'Moderate',
        'outlook': 'Hold / Range-bound',
        'confidence': confidence,
        'volatility_pct': 1.2,
        'momentum_pct': 0.0,
        'drawdown_pct': 1.0,
        'predicted_range': {
            'low': round(fallback_price * 0.988, 2),
            'high': round(fallback_price * 1.012, 2)
        },
        'summary': 'Using fallback data. Risk is estimated as moderate until fresh live candles arrive.'
    }

def clamp(value, minimum, maximum):
    return max(minimum, min(value, maximum))

def calculate_risk_score(volatility_pct, downside_volatility_pct, drawdown_pct, momentum_pct):
    normalized_volatility = clamp((volatility_pct / 4.5) * 100, 0, 100)
    normalized_downside = clamp((downside_volatility_pct / 3.5) * 100, 0, 100)
    normalized_drawdown = clamp((drawdown_pct / 12.0) * 100, 0, 100)
    normalized_momentum_penalty = clamp((max(-momentum_pct, 0) / 6.0) * 100, 0, 100)
    score = (
        normalized_volatility * 0.35 +
        normalized_downside * 0.25 +
        normalized_drawdown * 0.20 +
        normalized_momentum_penalty * 0.20
    )
    return int(round(clamp(score, 5, 95)))

def classify_risk(score):
    if score >= 75:
        return 'Severe'
    if score >= 56:
        return 'High'
    if score >= 36:
        return 'Moderate'
    return 'Low'

def derive_outlook(label, momentum_pct, drawdown_pct):
    if label in ('High', 'Severe') and momentum_pct < -1.0:
        return 'Defensive / Downtrend risk'
    if label in ('High', 'Severe'):
        return 'Volatile / Breakout risk'
    if momentum_pct > 1.5 and drawdown_pct < 4.0:
        return 'Bullish bias'
    if momentum_pct < -1.5:
        return 'Cautious bias'
    return 'Hold / Range-bound'

def summarize_risk(label, outlook, volatility_pct, drawdown_pct):
    return (
        f'{label} risk with a {outlook.lower()} outlook. '
        f'Estimated daily volatility is {volatility_pct:.2f}% and recent drawdown is {drawdown_pct:.2f}%.'
    )

def build_risk_profile(symbol, history_points=None, current_price=None):
    cache_key = f'risk:{symbol}'
    if history_points is None:
        cached_risk = get_cached_entry(risk_cache, cache_key, RISK_TTL_SECONDS)
        if cached_risk is not None:
            return cached_risk
        if is_in_cooldown(risk_cache, cache_key):
            return get_cached_value(
                risk_cache,
                cache_key,
                build_fallback_risk(symbol, current_price)
            )

    try:
        if history_points is None:
            with suppress_yfinance_noise():
                ticker = yf.Ticker(symbol)
                df = ticker.history(period='1mo', interval='1d')
            history_points = []
            if not df.empty:
                for idx, row in df.iterrows():
                    history_points.append({
                        'datetime': idx.strftime('%Y-%m-%d %H:%M:%S'),
                        'open': float(row['Open']),
                        'high': float(row['High']),
                        'low': float(row['Low']),
                        'close': float(row['Close'])
                    })

        closes = [float(point['close']) for point in (history_points or []) if point.get('close') is not None]
        if not closes:
            fallback_risk = build_fallback_risk(symbol, current_price)
            if history_points is None:
                set_cache_failure(risk_cache, cache_key, fallback_risk)
            return fallback_risk

        live_price = float(current_price if current_price is not None else get_live_price(symbol, closes[-1]))
        closes[-1] = live_price
        returns = []
        for index in range(1, len(closes)):
            previous_close = closes[index - 1]
            current_close = closes[index]
            if previous_close:
                returns.append((current_close - previous_close) / previous_close)

        if returns:
            volatility_pct = statistics.pstdev(returns) * 100
            downside_returns = [value for value in returns if value < 0]
            downside_volatility_pct = (statistics.pstdev(downside_returns) * 100) if downside_returns else 0.0
        else:
            volatility_pct = 0.0
            downside_volatility_pct = 0.0

        window = closes[-6:] if len(closes) >= 6 else closes
        baseline_price = window[0] if window and window[0] else live_price
        momentum_pct = 0.0 if baseline_price == 0 else ((live_price - baseline_price) / baseline_price) * 100
        rolling_peak = max(closes) if closes else live_price
        drawdown_pct = 0.0 if rolling_peak == 0 else ((rolling_peak - live_price) / rolling_peak) * 100
        projected_swing_pct = max(volatility_pct * 1.65, 0.35)
        predicted_low = round(live_price * (1 - (projected_swing_pct / 100)), 2)
        predicted_high = round(live_price * (1 + (projected_swing_pct / 100)), 2)
        score = calculate_risk_score(volatility_pct, downside_volatility_pct, drawdown_pct, momentum_pct)
        label = classify_risk(score)
        outlook = derive_outlook(label, momentum_pct, drawdown_pct)
        confidence = round(clamp(0.42 + min(len(closes), 22) / 40, 0.42, 0.95), 2)
        profile = {
            'symbol': symbol,
            'score': score,
            'label': label,
            'outlook': outlook,
            'confidence': confidence,
            'volatility_pct': round(volatility_pct, 2),
            'momentum_pct': round(momentum_pct, 2),
            'drawdown_pct': round(drawdown_pct, 2),
            'predicted_range': {
                'low': predicted_low,
                'high': predicted_high
            },
            'summary': summarize_risk(label, outlook, volatility_pct, drawdown_pct)
        }
        if history_points is None:
            set_cache_success(risk_cache, cache_key, profile)
        return profile
    except Exception:
        fallback_risk = build_fallback_risk(symbol, current_price)
        if history_points is None:
            set_cache_failure(risk_cache, cache_key, fallback_risk)
        return fallback_risk

def get_prediction_step_delta(period):
    return {
        '1d': timedelta(minutes=30),
        '5d': timedelta(hours=4),
        '1mo': timedelta(days=3),
        '3mo': timedelta(days=7),
        '6mo': timedelta(days=14),
        '1y': timedelta(days=30),
        '5y': timedelta(days=90)
    }.get(period, timedelta(days=1))

def get_prediction_step_count(period):
    return {
        '1d': 6,
        '5d': 6,
        '1mo': 6,
        '3mo': 5,
        '6mo': 5,
        '1y': 4,
        '5y': 4
    }.get(period, 5)

def parse_history_timestamp(value):
    try:
        return datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError):
        return utc_now()

def build_prediction_candles(symbol, history_points, risk_profile, period):
    history_points = history_points or []
    if not history_points:
        last_price = DEFAULT_PRICES.get(symbol, 100.0)
        history_points = [{
            'datetime': utc_now().strftime('%Y-%m-%d %H:%M:%S'),
            'open': last_price,
            'high': last_price,
            'low': last_price,
            'close': last_price
        }]

    last_point = history_points[-1]
    previous_close = float(last_point.get('close') or DEFAULT_PRICES.get(symbol, 100.0))
    current_time = parse_history_timestamp(last_point.get('datetime'))
    step_delta = get_prediction_step_delta(period)
    step_count = get_prediction_step_count(period)
    volatility_pct = max(float(risk_profile.get('volatility_pct', 0.8)), 0.35)
    score = float(risk_profile.get('score', 50))
    momentum_pct = float(risk_profile.get('momentum_pct', 0.0))
    label = risk_profile.get('label', 'Moderate')
    outlook = (risk_profile.get('outlook') or '').lower()
    base_drift = momentum_pct / 100 / max(step_count, 1)

    if 'bullish' in outlook:
        base_drift += 0.0035
    elif 'cautious' in outlook or 'defensive' in outlook:
        base_drift -= 0.003
    elif label in ('High', 'Severe'):
        base_drift -= 0.0015

    candles = []
    for step in range(1, step_count + 1):
        cycle = math.sin(step * 1.18) * (volatility_pct / 100) * 0.55
        risk_drag = (score / 100) * 0.0015
        candle_change_pct = clamp(base_drift + cycle - risk_drag, -(volatility_pct / 100) * 1.6, (volatility_pct / 100) * 1.6)
        open_price = previous_close
        close_price = max(open_price * (1 + candle_change_pct), 0.01)
        wick_pct = max((volatility_pct / 100) * (0.65 + (step * 0.08)), 0.0035)
        high_price = max(open_price, close_price) * (1 + wick_pct)
        low_price = min(open_price, close_price) * max(1 - wick_pct, 0.01)
        current_time = current_time + step_delta
        candles.append({
            'datetime': current_time.strftime('%Y-%m-%d %H:%M:%S'),
            'open': round(open_price, 2),
            'high': round(high_price, 2),
            'low': round(low_price, 2),
            'close': round(close_price, 2),
            'direction': 'profit' if close_price >= open_price else 'loss'
        })
        previous_close = close_price

    return candles

def build_watchlist_entry(symbol):
    fallback_price = DEFAULT_PRICES.get(symbol, 0.0)
    previous_price = float(get_cached_value(quote_cache, symbol, fallback_price) or fallback_price or 0.0)
    price = get_live_price(symbol, fallback_price, allow_network=False)
    if previous_price == 0:
        previous_price = price
    percent_change = 0.0 if previous_price == 0 else ((price - previous_price) / previous_price) * 100
    return {
        'symbol': symbol,
        'price': price,
        'risk': build_fast_risk_profile(symbol, price, percent_change)
    }

def fetch_market_summary(symbol, ticker_symbol):
    fallback_price = DEFAULT_PRICES.get(ticker_symbol, 0.0)
    cached_summary = get_cached_entry(market_cache, ticker_symbol, MARKET_TTL_SECONDS)
    if cached_summary is not None:
        return cached_summary

    if is_in_cooldown(market_cache, ticker_symbol):
        return get_cached_value(
            market_cache,
            ticker_symbol,
            {
                'symbol': symbol,
                'price': fallback_price,
                'change': '0.00%',
                'risk': build_fallback_risk(ticker_symbol, fallback_price)
            }
        )

    try:
        with suppress_yfinance_noise():
            ticker = yf.Ticker(ticker_symbol)
            df = ticker.history(period='5d', interval='1d')
        if df.empty:
            price = get_live_price(ticker_symbol, fallback_price)
            summary = {
                'symbol': symbol,
                'price': price,
                'change': '0.00%',
                'risk': build_fast_risk_profile(ticker_symbol, price, 0.0)
            }
            set_cache_failure(market_cache, ticker_symbol, summary)
            return summary

        closes = df['Close'].dropna()
        current_price = float(closes.iloc[-1])
        previous_close = float(closes.iloc[-2]) if len(closes) > 1 else current_price
        percent_change = 0.0 if previous_close == 0 else ((current_price - previous_close) / previous_close) * 100
        change_text = f'{percent_change:+.2f}%'
        summary = {
            'symbol': symbol,
            'price': current_price,
            'change': change_text,
            'risk': build_fast_risk_profile(ticker_symbol, current_price, percent_change)
        }

        set_cache_success(quote_cache, ticker_symbol, current_price)
        set_cache_success(market_cache, ticker_symbol, summary)
        return summary
    except Exception:
        cached_price = get_live_price(ticker_symbol, fallback_price)
        summary = {
            'symbol': symbol,
            'price': cached_price,
            'change': '0.00%',
            'risk': build_fallback_risk(ticker_symbol, cached_price)
        }
        set_cache_failure(market_cache, ticker_symbol, summary)
        return summary

def build_fast_risk_profile(symbol, current_price, percent_change):
    score = int(round(clamp(28 + (abs(percent_change) * 11), 18, 82)))
    label = classify_risk(score)
    outlook = 'Bullish bias' if percent_change > 0.35 else 'Cautious bias' if percent_change < -0.35 else 'Hold / Range-bound'
    projected_swing_pct = max(abs(percent_change) * 1.35, 0.45)
    return {
        'symbol': symbol,
        'score': score,
        'label': label,
        'outlook': outlook,
        'confidence': 0.56,
        'volatility_pct': round(max(abs(percent_change), 0.45), 2),
        'momentum_pct': round(percent_change, 2),
        'drawdown_pct': round(max(abs(min(percent_change, 0)), 0.2), 2),
        'predicted_range': {
            'low': round(current_price * (1 - (projected_swing_pct / 100)), 2),
            'high': round(current_price * (1 + (projected_swing_pct / 100)), 2)
        },
        'summary': f'{label} live board risk. Short-term move is {percent_change:+.2f}% with a {outlook.lower()} outlook.'
    }

def fetch_stock_snapshot(symbol, fast_mode=False):
    symbol = symbol.upper()
    fallback_price = DEFAULT_PRICES.get(symbol, 100.0)
    metadata = STOCK_UNIVERSE_LOOKUP.get(symbol, {})
    cache_key = f'stock:{symbol}'
    cached_summary = get_cached_entry(market_cache, cache_key, MARKET_TTL_SECONDS)
    if cached_summary is not None and not fast_mode:
        return cached_summary

    if is_in_cooldown(market_cache, cache_key) and not fast_mode:
        return get_cached_value(
            market_cache,
            cache_key,
            {
                'symbol': symbol,
                'name': metadata.get('name', symbol),
                'exchange': metadata.get('exchange', 'Market'),
                'price': fallback_price,
                'change': '0.00%',
                'risk': build_fallback_risk(symbol, fallback_price)
            }
        )

    if fast_mode:
        live_price = get_live_price(symbol, fallback_price, allow_network=False)
        previous_price = cached_summary['price'] if cached_summary else fallback_price
        if previous_price == 0:
            previous_price = fallback_price if fallback_price else live_price
        percent_change = 0.0 if previous_price == 0 else ((live_price - previous_price) / previous_price) * 100
        summary = {
            'symbol': symbol,
            'name': metadata.get('name', symbol),
            'exchange': metadata.get('exchange', 'Market'),
            'price': live_price,
            'change': f'{percent_change:+.2f}%',
            'risk': build_fast_risk_profile(symbol, live_price, percent_change)
        }
        set_cache_success(market_cache, cache_key, summary)
        return summary

    try:
        with suppress_yfinance_noise():
            ticker = yf.Ticker(symbol)
            df = ticker.history(period='5d', interval='1d')

        closes = df['Close'].dropna() if not df.empty else []
        if len(closes):
            current_price = float(closes.iloc[-1])
            previous_close = float(closes.iloc[-2]) if len(closes) > 1 else current_price
        else:
            current_price = get_live_price(symbol, fallback_price)
            previous_close = current_price

        percent_change = 0.0 if previous_close == 0 else ((current_price - previous_close) / previous_close) * 100
        summary = {
            'symbol': symbol,
            'name': metadata.get('name', symbol),
            'exchange': metadata.get('exchange', 'Market'),
            'price': current_price,
            'change': f'{percent_change:+.2f}%',
            'risk': build_risk_profile(symbol, current_price=current_price)
        }
        set_cache_success(quote_cache, symbol, current_price)
        set_cache_success(market_cache, cache_key, summary)
        return summary
    except Exception:
        live_price = get_live_price(symbol, fallback_price)
        summary = {
            'symbol': symbol,
            'name': metadata.get('name', symbol),
            'exchange': metadata.get('exchange', 'Market'),
            'price': live_price,
            'change': '0.00%',
            'risk': build_fallback_risk(symbol, live_price)
        }
        set_cache_failure(market_cache, cache_key, summary)
        return summary

def entry_matches_query(entry, query):
    if not query:
        return True

    symbol = entry['symbol']
    haystacks = [
        symbol.lower(),
        entry['name'].lower(),
        entry['exchange'].lower()
    ] + STOCK_SEARCH_ALIASES.get(symbol, [])
    return any(query in value for value in haystacks)

class suppress_yfinance_noise:
    def __enter__(self):
        self.stdout = StringIO()
        self.stderr = StringIO()
        self._stdout_cm = redirect_stdout(self.stdout)
        self._stderr_cm = redirect_stderr(self.stderr)
        self._stdout_cm.__enter__()
        self._stderr_cm.__enter__()

    def __exit__(self, exc_type, exc, tb):
        self._stderr_cm.__exit__(exc_type, exc, tb)
        self._stdout_cm.__exit__(exc_type, exc, tb)

def get_cached_entry(cache, key, ttl_seconds):
    with quote_cache_lock:
        entry = cache.get(key)
        if not entry:
            return None
        if utc_now() - entry['timestamp'] <= timedelta(seconds=ttl_seconds):
            return entry['value']
        return None

def get_cached_value(cache, key, fallback):
    with quote_cache_lock:
        entry = cache.get(key)
        return entry['value'] if entry else fallback

def is_in_cooldown(cache, key):
    with quote_cache_lock:
        entry = cache.get(key)
        if not entry:
            return False
        return entry.get('cooldown_until') and entry['cooldown_until'] > utc_now()

def set_cache_success(cache, key, value):
    with quote_cache_lock:
        cache[key] = {
            'value': value,
            'timestamp': utc_now(),
            'cooldown_until': None
        }

def set_cache_failure(cache, key, value):
    with quote_cache_lock:
        cache[key] = {
            'value': value,
            'timestamp': utc_now(),
            'cooldown_until': utc_now() + timedelta(seconds=FAIL_COOLDOWN_SECONDS)
        }

def build_fallback_history(symbol, period):
    fallback_price = get_live_price(symbol, DEFAULT_PRICES.get(symbol, 100.0))
    points_map = {
        '1d': 12,
        '5d': 10,
        '1mo': 12,
        '3mo': 12,
        '6mo': 12,
        '1y': 12,
        '5y': 12
    }
    total_points = points_map.get(period, 12)
    now = utc_now()
    data = []
    for index in range(total_points):
        timestamp = now - timedelta(hours=(total_points - index))
        drift = (index - (total_points / 2)) / max(total_points, 1)
        wave = math.sin((index + len(symbol)) * 0.85) * 0.012
        close = max(fallback_price * (1 + (drift * 0.015) + wave), 0.01)
        open_price = max(close * (1 - 0.004 + (math.cos(index) * 0.0025)), 0.01)
        high = max(open_price, close) * 1.006
        low = min(open_price, close) * 0.994
        data.append({
            'datetime': timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            'open': round(open_price, 2),
            'high': round(high, 2),
            'low': round(low, 2),
            'close': round(close, 2)
        })
    return data

def apply_live_price_to_history(symbol, history_points):
    if not history_points:
        return history_points

    history = [dict(point) for point in history_points]
    live_price = get_live_price(symbol, history[-1].get('close', DEFAULT_PRICES.get(symbol, 100.0)))
    latest = history[-1]
    latest['close'] = round(live_price, 2)
    latest['high'] = round(max(float(latest.get('high', live_price)), live_price), 2)
    latest['low'] = round(min(float(latest.get('low', live_price)), live_price), 2)
    if not latest.get('open'):
        latest['open'] = round(float(latest['close']), 2)
    history[-1] = latest
    return history

def get_market_overview():
    return {
        key.lower(): fetch_market_summary(key, ticker_symbol)
        for key, ticker_symbol in MARKET_SYMBOLS.items()
    }

# Real-time stock updates
def update_stocks():
    while True:
        data = {
            'watchlist': [
                build_watchlist_entry(symbol)
                for symbol in FEATURED_WATCHLIST_SYMBOLS
            ],
            'markets': get_market_overview()
        }
        socketio.emit('stock_update', data)
        time.sleep(10)

def ensure_stock_thread():
    global stock_thread_started
    with stock_thread_lock:
        if stock_thread_started:
            return
        threading.Thread(target=update_stocks, daemon=True).start()
        stock_thread_started = True

@socketio.on('connect')
def handle_connect():
    ensure_stock_thread()
    data = {
        'watchlist': [
            build_watchlist_entry(symbol)
            for symbol in FEATURED_WATCHLIST_SYMBOLS
        ],
        'markets': get_market_overview()
    }
    emit('stock_update', data)

@app.errorhandler(Exception)
def handle_application_error(error):
    if request.path.startswith('/api/'):
        app.logger.exception('API request failed: %s', error)
        return jsonify({'error': 'Server error. Please try again.'}), 500
    raise error

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    socketio.run(
        app,
        debug=app.config.get('DEBUG', False),
        use_reloader=False,
        allow_unsafe_werkzeug=True
    )
