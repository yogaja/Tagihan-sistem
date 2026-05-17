import os, io, hashlib, zipfile, datetime, struct, zlib as z2
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, abort, send_file, make_response
from database import (init_db, get_all_customers, get_customer_by_id, add_customer, add_transaction,
                       add_payment, get_transaction_by_id, update_transaction, delete_transaction,
                       get_payment_by_id, update_payment, delete_payment, archive_customer,
                       restore_customer, get_archived_customers,
                       get_transactions_filtered, get_payments_filtered, check_login, calculate_saldo)
from excel_export import generate_excel

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'tagayam_secret_key_2025')

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def number_format(value):
    try:
        v = float(value)
        if v == int(v):
            return f"{int(v):,}".replace(",", ".")
        return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except:
        return str(value)

app.jinja_env.filters['number_format'] = number_format

@app.context_processor
def inject_today():
    return {'today': datetime.date.today().isoformat(), 'now_date': datetime.date.today().isoformat()}

@app.route('/')
def index():
    if session.get('logged_in'):
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('logged_in'):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        if check_login(username, password):
            session['logged_in'] = True
            session['username'] = username
            return redirect(url_for('dashboard'))
        else:
            return render_template('login_view.html', error='Username atau Password salah')
    return render_template('login_view.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    customers = get_all_customers()
    success = session.pop('success', None)
    error = session.pop('error', None)
    return render_template('dashboard_view.html', customers=customers, success=success, error=error)

@app.route('/dashboard/detail/<int:customer_id>')
@login_required
def detail(customer_id):
    customer = get_customer_by_id(customer_id)
    if not customer:
        abort(404)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    filter_applied = False
    if start_date and end_date:
        customer['transactions'] = get_transactions_filtered(customer_id, start_date, end_date)
        customer['payments'] = get_payments_filtered(customer_id, start_date, end_date)
        filter_applied = True
    customers = get_all_customers()
    archived_customers = get_archived_customers()
    return render_template('customer_detail_view.html', customer=customer, customers=customers,
                         archived_customers=archived_customers, filter_applied=filter_applied,
                         start_date=start_date or '', end_date=end_date or '')

@app.route('/dashboard/tambah_transaksi', methods=['POST'])
@login_required
def tambah_transaksi():
    name = request.form.get('customer_name', '')
    trans_date = request.form.get('trans_date', '')
    weight_kg = float(request.form.get('weight_kg', 0))
    price_per_kg = float(request.form.get('price_per_kg', 0))
    if weight_kg <= 0 or price_per_kg <= 0:
        session['error'] = 'Berat dan harga harus lebih dari 0'
        return redirect(url_for('dashboard'))
    cid = add_customer(name)
    add_transaction(cid, trans_date, weight_kg, price_per_kg)
    return redirect(url_for('dashboard'))

@app.route('/dashboard/bayar/<int:customer_id>', methods=['POST'])
@login_required
def bayar(customer_id):
    dibayar = float(request.form.get('dibayar', 0))
    pay_date = request.form.get('pay_date', '') or datetime.date.today().isoformat()
    if dibayar <= 0:
        session['error'] = 'Nominal pembayaran harus lebih dari 0'
        return redirect(url_for('dashboard'))
    customer = get_customer_by_id(customer_id)
    if not customer:
        session['error'] = 'Pelanggan tidak ditemukan'
        return redirect(url_for('dashboard'))
    add_payment(customer_id, pay_date, dibayar)
    return redirect(url_for('dashboard'))

@app.route('/dashboard/edit_transaction', methods=['POST'])
@login_required
def edit_transaction():
    tid = request.form.get('transaction_id')
    weight = float(request.form.get('weight_kg', 0))
    price = float(request.form.get('price_per_kg', 0))
    trans_date = request.form.get('trans_date', '')
    if not tid or not weight or not price or not trans_date:
        return jsonify(success=False, message='Data tidak lengkap')
    if weight <= 0 or price <= 0:
        return jsonify(success=False, message='Berat dan harga harus lebih dari 0')
    old = get_transaction_by_id(tid)
    if not old:
        return jsonify(success=False, message='Transaksi tidak ditemukan')
    update_transaction(tid, trans_date, weight, price)
    t = get_transaction_by_id(tid)
    c = get_customer_by_id(t['customer_id'])
    return jsonify(success=True, message='Transaksi berhasil diperbarui', transaction=t,
                  customer_totals=dict(total_tagihan=c['total_tagihan'], total_dibayar=c['total_dibayar'], sisa=c['sisa']))

@app.route('/dashboard/delete_transaction', methods=['POST'])
@login_required
def del_transaction():
    tid = request.form.get('transaction_id')
    if not tid:
        return jsonify(success=False, message='ID transaksi tidak valid')
    t = get_transaction_by_id(tid)
    if not t:
        return jsonify(success=False, message='Transaksi tidak ditemukan')
    delete_transaction(tid)
    return jsonify(success=True, message='Transaksi berhasil dihapus')

@app.route('/dashboard/edit_payment', methods=['POST'])
@login_required
def edit_payment_route():
    pid = request.form.get('payment_id')
    amount = float(request.form.get('amount', 0))
    pay_date = request.form.get('pay_date', '')
    if not pid or not amount or not pay_date:
        return jsonify(success=False, message='Data tidak lengkap')
    if amount <= 0:
        return jsonify(success=False, message='Nominal harus lebih dari 0')
    old = get_payment_by_id(pid)
    if not old:
        return jsonify(success=False, message='Pembayaran tidak ditemukan')
    update_payment(pid, pay_date, amount)
    return jsonify(success=True, message='Pembayaran berhasil diperbarui')

@app.route('/dashboard/delete_payment', methods=['POST'])
@login_required
def del_payment():
    pid = request.form.get('payment_id')
    if not pid:
        return jsonify(success=False, message='ID pembayaran tidak valid')
    p = get_payment_by_id(pid)
    if not p:
        return jsonify(success=False, message='Pembayaran tidak ditemukan')
    delete_payment(pid)
    return jsonify(success=True, message='Pembayaran berhasil dihapus')

@app.route('/dashboard/hapus_pelanggan/<int:customer_id>')
@login_required
def hapus_pelanggan(customer_id):
    customer = get_customer_by_id(customer_id)
    if not customer:
        abort(404)
    if customer['sisa'] > 0:
        session['error'] = 'Hanya pelanggan yang sudah lunas yang bisa dihapus!'
        return redirect(url_for('dashboard'))
    archive_customer(customer_id)
    session['success'] = 'Pelanggan berhasil dihapus dari daftar (data transaksi tetap tersimpan)'
    return redirect(url_for('dashboard'))

@app.route('/dashboard/restore_customer', methods=['POST'])
@login_required
def restore_customer_route():
    cid = request.form.get('customer_id')
    if not cid:
        return jsonify(success=False, message='ID pelanggan tidak valid')
    customer = get_customer_by_id(cid)
    if not customer:
        return jsonify(success=False, message='Pelanggan tidak ditemukan')
    restore_customer(cid)
    return jsonify(success=True, message='Pelanggan berhasil dipulihkan')

@app.route('/dashboard/generate_invoice', methods=['POST'])
@login_required
def generate_invoice():
    cid = request.form.get('customer_id')
    filter_start = request.form.get('filter_start_date', '')
    filter_end = request.form.get('filter_end_date', '')
    bank_name = request.form.get('bank_name', '')
    account_holder = request.form.get('account_holder', '')
    account_number = request.form.get('account_number', '')
    if not cid:
        return 'Customer ID tidak valid', 400
    customer = get_customer_by_id(cid)
    if not customer:
        return 'Pelanggan tidak ditemukan', 404
    ft = customer['transactions']
    fp = customer['payments']
    if filter_start and filter_end:
        ft = [t for t in ft if filter_start <= t['trans_date'] <= filter_end]
        fp = [p for p in fp if filter_start <= p['pay_date'] <= filter_end]
    ft.sort(key=lambda x: x['trans_date'])
    fp.sort(key=lambda x: x['pay_date'])
    total_trans = sum(t['weight_kg'] * t['price_per_kg'] for t in ft)
    total_paid = sum(p['amount'] for p in fp)
    now = datetime.datetime.now().strftime('%d-%m-%Y %H:%M:%S')
    return render_template('invoice_view.html', customer_name=customer['name'], customer_id=cid,
                         transactions=ft, payments=fp, total_transactions=total_trans,
                         total_paid=total_paid, balance=total_trans - total_paid,
                         generated_date=now, bank_name=bank_name,
                         account_holder=account_holder, account_number=account_number)

@app.route('/dashboard/export_to_excel')
@login_required
def export_to_excel():
    customers = get_all_customers()
    output = generate_excel(customers)
    fname = f"backup_tagihan_{datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.xlsx"
    return send_file(output, as_attachment=True, download_name=fname,
                    mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

# --- PWA Support ---
@app.route('/manifest.json')
def manifest():
    return jsonify(name="TagAyam - Tagihan Ayam", short_name="TagAyam", start_url="/",
                   display="standalone", background_color="#f8f9fa", theme_color="#0d6efd",
                   orientation="any", icons=[
                       {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                       {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"}])

@app.route('/sw.js')
def service_worker():
    resp = make_response("self.addEventListener('fetch',function(e){e.respondWith(fetch(e.request));});")
    resp.headers['Content-Type'] = 'application/javascript'
    return resp

@app.route('/icon-192.png')
@app.route('/icon-512.png')
def pwa_icon():
    size = 192 if '192' in request.path else 512
    def chunk(ctype, data):
        c = ctype + data
        return struct.pack('>I', len(data)) + c + struct.pack('>I', z2.crc32(c) & 0xffffffff)
    raw = b''
    for y in range(size):
        raw += b'\x00'
        for x in range(size):
            cx, cy, r = size//2, size//2, size//2-2
            raw += b'\x0d\x6e\xfd' if (x-cx)**2+(y-cy)**2 <= r**2 else b'\xf8\xf9\xfa'
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', z2.compress(raw)) + chunk(b'IEND', b'')
    resp = make_response(png)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400'
    return resp

# Initialize DB on import
init_db()

if __name__ == '__main__':
    import webbrowser, threading
    def open_browser():
        webbrowser.open('http://127.0.0.1:5000')
    threading.Timer(1.5, open_browser).start()
    print("\n" + "="*50)
    print("  TagAyam - Tagihan Ayam")
    print("  http://127.0.0.1:5000")
    print("="*50 + "\n")
    app.run(debug=False, host='0.0.0.0', port=5000)
