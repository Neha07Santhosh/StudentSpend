
from datetime import date
from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "studentspend-secret-key"

DB_PATH = Path(__file__).resolve().parent / "expenses.db"

# Monthly budget (change this amount whenever you want)
MONTHLY_BUDGET = 5000


# Database connection
def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# Create database tables
def init_db():
    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            transaction_type TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL,
            description TEXT,
            date TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES students(id)
        )
    """)

    conn.commit()
    conn.close()


# Homepage
@app.route('/')
def home():
    return render_template('index.html')


# Registration


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if not name or not email or not password or not confirm_password:
            return "Please fill in all fields."

        if password != confirm_password:
            return "Passwords do not match. Please go back and try again."

        conn = get_db_connection()

        existing_user = conn.execute(
            'SELECT * FROM students WHERE email = ?',
            (email,)
        ).fetchone()

        if existing_user:
            conn.close()
            return "Email already registered. Please login."

        hashed_password = generate_password_hash(password)

        conn.execute(
            'INSERT INTO students (name, email, password) VALUES (?, ?, ?)',
            (name, email, hashed_password)
        )

        conn.commit()
        conn.close()

        return redirect(url_for('login'))

    return render_template('register.html')

# Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']

        conn = get_db_connection()

        student = conn.execute(
            "SELECT * FROM students WHERE email = ?",
            (email,)
        ).fetchone()

        conn.close()

        if student and check_password_hash(student['password'], password):
            session['student_id'] = student['id']
            session['student_name'] = student['name']
            return redirect(url_for('dashboard'))

        return render_template('login.html', error="Invalid email or password")

    return render_template('login.html')


# Dashboard
@app.route('/dashboard')
def dashboard():
    if 'student_id' not in session:
        return redirect(url_for('login'))

    conn = get_db_connection()
    student_id = session['student_id']

    current_month = date.today().strftime('%Y-%m')
    month_label = date.today().strftime('%B %Y')

    # Monthly income
    income = conn.execute("""
        SELECT SUM(amount) FROM transactions
        WHERE student_id = ?
        AND transaction_type = 'Income'
        AND date LIKE ?
    """, (student_id, current_month + '%')).fetchone()[0] or 0

    # Monthly expenses
    expenses = conn.execute("""
        SELECT SUM(amount) FROM transactions
        WHERE student_id = ?
        AND transaction_type = 'Expense'
        AND date LIKE ?
    """, (student_id, current_month + '%')).fetchone()[0] or 0

    # All transactions
    transactions = conn.execute("""
        SELECT * FROM transactions
        WHERE student_id = ?
        ORDER BY date DESC, id DESC
    """, (student_id,)).fetchall()

    # Daily expenses for graph
    daily_expenses = conn.execute("""
        SELECT date, SUM(amount) AS total
        FROM transactions
        WHERE student_id = ?
        AND transaction_type = 'Expense'
        AND date LIKE ?
        GROUP BY date
        ORDER BY date
    """, (student_id, current_month + '%')).fetchall()

    graph_labels = [row['date'] for row in daily_expenses]
    graph_values = [row['total'] for row in daily_expenses]

    conn.close()

    balance = income - expenses

    # Budget progress
    budget_percentage = (expenses / MONTHLY_BUDGET * 100) if MONTHLY_BUDGET > 0 else 0
    progress_width = min(budget_percentage, 100)
    budget_remaining = MONTHLY_BUDGET - expenses

    return render_template(
        'dashboard.html',
        name=session['student_name'],
        income=income,
        expenses=expenses,
        balance=balance,
        transactions=transactions,
        current_month=current_month,
        month_label=month_label,
        budget=MONTHLY_BUDGET,
        budget_percentage=round(budget_percentage, 1),
        progress_width=progress_width,
        budget_remaining=budget_remaining,
        graph_labels=graph_labels,
        graph_values=graph_values
    )


# Logout
@app.route('/logout')
@app.route('/logout')
def logout():
    session.clear()
    return render_template('logout.html')

# Add transaction
@app.route('/add-transaction', methods=['GET', 'POST'])
def add_transaction():
    if 'student_id' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        transaction_type = request.form['transaction_type']
        category = request.form['category']
        amount = request.form['amount']
        description = request.form.get('description', '')
        transaction_date = request.form['date']

        try:
            amount = float(amount)

            if amount <= 0 or transaction_type not in ['Income', 'Expense']:
                raise ValueError

            conn = get_db_connection()

            conn.execute("""
                INSERT INTO transactions
                (student_id, transaction_type, category, amount, description, date)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                session['student_id'],
                transaction_type,
                category,
                amount,
                description,
                transaction_date
            ))

            conn.commit()
            conn.close()

            return redirect(url_for('dashboard'))

        except ValueError:
            return render_template(
                'add_transaction.html',
                error="Please enter a valid positive amount."
            )

    return render_template('add_transaction.html')


# Run application
if __name__ == '__main__':
    init_db()
    app.run(debug=True)
