import os, hashlib

DATABASE_URL = os.environ.get('DATABASE_URL', '')
USE_PG = DATABASE_URL.startswith('postgres')

if USE_PG:
    import psycopg2, psycopg2.extras
    # Render uses postgres:// but psycopg2 needs postgresql://
    if DATABASE_URL.startswith('postgres://'):
        DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql://', 1)

    def get_db():
        conn = psycopg2.connect(DATABASE_URL)
        return conn

    def fetchone(conn, sql, params=()):
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(sql, params)
        row = cur.fetchone()
        cur.close()
        return dict(row) if row else None

    def fetchall(conn, sql, params=()):
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        return [dict(r) for r in rows]

    def execute(conn, sql, params=()):
        cur = conn.cursor()
        cur.execute(sql, params)
        cur.close()

    PH = '%s'  # placeholder
else:
    import sqlite3
    _SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    DB_PATH = os.path.join(_SCRIPT_DIR, 'tagihan_ayam.db')

    def get_db():
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def fetchone(conn, sql, params=()):
        r = conn.execute(sql, params).fetchone()
        return dict(r) if r else None

    def fetchall(conn, sql, params=()):
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def execute(conn, sql, params=()):
        conn.execute(sql, params)

    PH = '?'  # placeholder

def init_db():
    conn = get_db()
    if USE_PG:
        cur = conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS admin (
            id_admin SERIAL PRIMARY KEY, username VARCHAR(50) UNIQUE NOT NULL, password VARCHAR(255) NOT NULL)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS customers (
            id SERIAL PRIMARY KEY, name VARCHAR(100) NOT NULL, saldo DOUBLE PRECISION DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, is_archived SMALLINT DEFAULT 0)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS transactions (
            id SERIAL PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
            trans_date DATE NOT NULL, weight_kg DOUBLE PRECISION NOT NULL, price_per_kg DOUBLE PRECISION NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS payments (
            id SERIAL PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
            pay_date DATE NOT NULL, amount DOUBLE PRECISION NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        cur.close()
    else:
        conn.execute("""CREATE TABLE IF NOT EXISTS admin (
            id_admin INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE, password TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, saldo REAL DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now','localtime')), is_archived INTEGER DEFAULT 0)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER NOT NULL,
            trans_date TEXT NOT NULL, weight_kg REAL NOT NULL, price_per_kg REAL NOT NULL,
            created_at TEXT DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER NOT NULL,
            pay_date TEXT NOT NULL, amount REAL NOT NULL,
            created_at TEXT DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE)""")

    # Default admin
    r = fetchone(conn, f"SELECT * FROM admin WHERE username={PH}", ('admin',))
    if not r:
        execute(conn, f"INSERT INTO admin (username, password) VALUES ({PH}, {PH})",
                ('admin', hashlib.md5('1234'.encode()).hexdigest()))

    # Sample data
    r = fetchone(conn, "SELECT COUNT(*) as cnt FROM customers")
    if r and r['cnt'] == 0:
        execute(conn, f"INSERT INTO customers (name) VALUES ({PH})", ('pak adi',))
        execute(conn, f"INSERT INTO customers (name) VALUES ({PH})", ('bu siti',))
        for row in [(1,'2025-03-01',30,20000),(1,'2025-03-02',20,30000),(1,'2025-03-03',10,20000),
                     (2,'2025-03-01',30,20000),(2,'2025-03-02',10,20000),(2,'2025-03-03',20,30000)]:
            execute(conn, f"INSERT INTO transactions (customer_id, trans_date, weight_kg, price_per_kg) VALUES ({PH},{PH},{PH},{PH})", row)
        for row in [(1,'2025-03-02',400000),(2,'2025-03-02',1400000)]:
            execute(conn, f"INSERT INTO payments (customer_id, pay_date, amount) VALUES ({PH},{PH},{PH})", row)
    conn.commit()
    conn.close()

# ============ Model Functions ============
def calculate_saldo(customer_id):
    conn = get_db()
    r = fetchone(conn, f"""SELECT
        COALESCE((SELECT SUM(weight_kg * price_per_kg) FROM transactions WHERE customer_id = {PH}), 0) AS total_tagihan,
        COALESCE((SELECT SUM(amount) FROM payments WHERE customer_id = {PH} AND amount > 0), 0) AS total_dibayar
    """, (customer_id, customer_id))
    conn.close()
    return max(0, r['total_dibayar'] - r['total_tagihan']) if r else 0

def _enrich_customer(conn, d):
    d['transactions'] = fetchall(conn, f"SELECT * FROM transactions WHERE customer_id={PH} ORDER BY trans_date ASC", (d['id'],))
    d['payments'] = fetchall(conn, f"SELECT * FROM payments WHERE customer_id={PH} ORDER BY pay_date ASC", (d['id'],))
    # Convert date objects to strings for PostgreSQL compatibility
    for t in d['transactions']:
        t['trans_date'] = str(t['trans_date'])
        t['weight_kg'] = float(t['weight_kg'])
        t['price_per_kg'] = float(t['price_per_kg'])
    for p in d['payments']:
        p['pay_date'] = str(p['pay_date'])
        p['amount'] = float(p['amount'])
    d['total_tagihan'] = float(d['total_tagihan'])
    d['total_dibayar'] = float(d['total_dibayar'])
    d['sisa'] = d['total_tagihan'] - d['total_dibayar']
    d['status'] = 'lunas' if d['sisa'] <= 0 else 'belum lunas'
    d['saldo'] = calculate_saldo(d['id'])
    return d

def get_all_customers():
    conn = get_db()
    rows = fetchall(conn, """SELECT c.id, c.name, c.saldo,
        COALESCE((SELECT SUM(weight_kg * price_per_kg) FROM transactions WHERE customer_id = c.id), 0) AS total_tagihan,
        COALESCE((SELECT SUM(amount) FROM payments WHERE customer_id = c.id AND amount > 0), 0) AS total_dibayar
        FROM customers c WHERE c.is_archived = 0 ORDER BY c.name ASC""")
    result = [_enrich_customer(conn, d) for d in rows]
    conn.close()
    return result

def get_customer_by_id(customer_id):
    conn = get_db()
    d = fetchone(conn, f"""SELECT c.id, c.name, c.saldo,
        COALESCE((SELECT SUM(weight_kg * price_per_kg) FROM transactions WHERE customer_id = c.id), 0) AS total_tagihan,
        COALESCE((SELECT SUM(amount) FROM payments WHERE customer_id = c.id AND amount > 0), 0) AS total_dibayar
        FROM customers c WHERE c.id = {PH}""", (customer_id,))
    if d:
        _enrich_customer(conn, d)
    conn.close()
    return d

def get_transactions_filtered(cid, start=None, end=None):
    conn = get_db()
    if start and end:
        rows = fetchall(conn, f"SELECT * FROM transactions WHERE customer_id={PH} AND trans_date>={PH} AND trans_date<={PH} ORDER BY trans_date ASC", (cid, start, end))
    else:
        rows = fetchall(conn, f"SELECT * FROM transactions WHERE customer_id={PH} ORDER BY trans_date ASC", (cid,))
    conn.close()
    for t in rows:
        t['trans_date'] = str(t['trans_date']); t['weight_kg'] = float(t['weight_kg']); t['price_per_kg'] = float(t['price_per_kg'])
    return rows

def get_payments_filtered(cid, start=None, end=None):
    conn = get_db()
    if start and end:
        rows = fetchall(conn, f"SELECT * FROM payments WHERE customer_id={PH} AND pay_date>={PH} AND pay_date<={PH} ORDER BY pay_date ASC", (cid, start, end))
    else:
        rows = fetchall(conn, f"SELECT * FROM payments WHERE customer_id={PH} ORDER BY pay_date ASC", (cid,))
    conn.close()
    for p in rows:
        p['pay_date'] = str(p['pay_date']); p['amount'] = float(p['amount'])
    return rows

def add_customer(name):
    conn = get_db()
    existing = fetchone(conn, f"SELECT * FROM customers WHERE name={PH}", (name,))
    if existing:
        if existing['is_archived'] == 1:
            execute(conn, f"UPDATE customers SET is_archived=0 WHERE id={PH}", (existing['id'],))
            conn.commit()
        conn.close()
        return existing['id']
    execute(conn, f"INSERT INTO customers (name) VALUES ({PH})", (name,))
    conn.commit()
    if USE_PG:
        r = fetchone(conn, "SELECT currval(pg_get_serial_sequence('customers','id')) as id")
        cid = r['id']
    else:
        cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.close()
    return cid

def add_transaction(cid, trans_date, weight_kg, price_per_kg):
    conn = get_db()
    execute(conn, f"INSERT INTO transactions (customer_id, trans_date, weight_kg, price_per_kg) VALUES ({PH},{PH},{PH},{PH})",
            (cid, trans_date, weight_kg, price_per_kg))
    conn.commit(); conn.close(); return True

def add_payment(cid, pay_date, amount):
    conn = get_db()
    execute(conn, f"INSERT INTO payments (customer_id, pay_date, amount) VALUES ({PH},{PH},{PH})", (cid, pay_date, amount))
    conn.commit(); conn.close(); return True

def get_transaction_by_id(tid):
    conn = get_db()
    r = fetchone(conn, f"SELECT * FROM transactions WHERE id={PH}", (tid,))
    conn.close()
    if r:
        r['trans_date'] = str(r['trans_date']); r['weight_kg'] = float(r['weight_kg']); r['price_per_kg'] = float(r['price_per_kg'])
    return r

def update_transaction(tid, trans_date, weight_kg, price_per_kg):
    conn = get_db()
    execute(conn, f"UPDATE transactions SET trans_date={PH}, weight_kg={PH}, price_per_kg={PH} WHERE id={PH}", (trans_date, weight_kg, price_per_kg, tid))
    conn.commit(); conn.close(); return True

def delete_transaction(tid):
    conn = get_db(); execute(conn, f"DELETE FROM transactions WHERE id={PH}", (tid,)); conn.commit(); conn.close(); return True

def get_payment_by_id(pid):
    conn = get_db()
    r = fetchone(conn, f"SELECT * FROM payments WHERE id={PH}", (pid,))
    conn.close()
    if r:
        r['pay_date'] = str(r['pay_date']); r['amount'] = float(r['amount'])
    return r

def update_payment(pid, pay_date, amount):
    conn = get_db()
    execute(conn, f"UPDATE payments SET pay_date={PH}, amount={PH} WHERE id={PH}", (pay_date, amount, pid))
    conn.commit(); conn.close(); return True

def delete_payment(pid):
    conn = get_db(); execute(conn, f"DELETE FROM payments WHERE id={PH}", (pid,)); conn.commit(); conn.close(); return True

def archive_customer(cid):
    conn = get_db(); execute(conn, f"UPDATE customers SET is_archived=1 WHERE id={PH}", (cid,)); conn.commit(); conn.close(); return True

def restore_customer(cid):
    conn = get_db(); execute(conn, f"UPDATE customers SET is_archived=0 WHERE id={PH}", (cid,)); conn.commit(); conn.close(); return True

def get_archived_customers():
    conn = get_db()
    rows = fetchall(conn, """SELECT c.id, c.name, c.saldo,
        COALESCE((SELECT SUM(weight_kg * price_per_kg) FROM transactions WHERE customer_id = c.id), 0) AS total_tagihan,
        COALESCE((SELECT SUM(amount) FROM payments WHERE customer_id = c.id AND amount > 0), 0) AS total_dibayar
        FROM customers c WHERE c.is_archived = 1 ORDER BY c.name ASC""")
    result = [_enrich_customer(conn, d) for d in rows]
    conn.close()
    return result

def check_login(username, password):
    conn = get_db()
    md5_pass = hashlib.md5(password.encode()).hexdigest()
    r = fetchone(conn, f"SELECT * FROM admin WHERE username={PH}", (username,))
    conn.close()
    if r and len(r['password']) == 32:
        return md5_pass == r['password']
    return False
