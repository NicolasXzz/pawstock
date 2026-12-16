import argparse
import hashlib
import hmac
import os
import re
import secrets
import time
from contextlib import closing
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from database import IntegrityError, connect, setup_lock, create_tables
from storefront import render_product_detail, render_store

ROOT = Path(__file__).resolve().parent
TTL = 8 * 3600
ACTIONS = {'read': 'Lihat', 'create': 'Tambah', 'update': 'Ubah', 'delete': 'Hapus'}
MODULES = {
    'products': ('Produk', 'PR', 'Kelola katalog, harga, dan persediaan toko.',
                 [('sku', 'SKU'), ('name', 'Nama produk'), ('category_id', 'Kategori'),
                  ('price', 'Harga (Rp)'), ('stock', 'Stok')]),
    'categories': ('Kategori', 'KT', 'Kelompokkan produk agar katalog mudah dikelola.',
                   [('name', 'Nama kategori'), ('description', 'Deskripsi')]),
    'customers': ('Pelanggan', 'PL', 'Simpan dan perbarui kontak pelanggan toko.',
                  [('name', 'Nama pelanggan'), ('phone', 'Nomor telepon'), ('email', 'Email')]),
}
PERMISSIONS = [f'{module}.{action}' for module in MODULES for action in ACTIONS] + ['rbac.manage']
ROLES = {1: 'Admin', 2: 'Staf Gudang', 3: 'Kasir'}
CUSTOMER_ROLE = 'Pelanggan'
DEFAULTS = {
    1: PERMISSIONS,
    2: [f'{module}.{action}' for module in ('products', 'categories') for action in ACTIONS],
    3: ['products.read', 'categories.read', 'customers.read', 'customers.create', 'customers.update'],
}


def digest(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 600_000).hex()


def password_hash(password):
    salt = secrets.token_bytes(16)
    return f'{salt.hex()}:{digest(password, salt)}'


def initialize():
    with closing(connect()) as db, setup_lock(db):
        create_tables(db)
        with db:
            if db.execute('SELECT 1 FROM roles LIMIT 1').fetchone():
                return
            db.executemany('INSERT INTO roles VALUES (%s, %s)', [*ROLES.items(), (4, CUSTOMER_ROLE)])
            db.executemany('INSERT INTO permissions VALUES (%s)', [(p,) for p in PERMISSIONS])
            db.executemany('INSERT INTO role_permissions VALUES (%s, %s)',
                           [(role, p) for role, codes in DEFAULTS.items() for p in codes])
            db.executemany('INSERT INTO users (username, password_hash, role_id) VALUES (%s, %s, %s)',
                           [(name, password_hash('Pawstock123!'), role) for role, name in
                            enumerate(('admin', 'gudang', 'kasir'), 1)])
            db.executemany('INSERT INTO categories VALUES (%s, %s, %s)', [
                (1, 'Makanan', 'Pakan kering dan basah untuk hewan peliharaan.'),
                (2, 'Perawatan', 'Perlengkapan mandi dan kebersihan.'),
                (3, 'Aksesori', 'Perlengkapan bermain dan kebutuhan harian.'),
            ])
            db.executemany('INSERT INTO products VALUES (%s, %s, %s, %s, %s, %s)', [
                (1, 'MKN-001', 'Pakan Kucing Salmon 1 kg', 1, 89000, 24),
                (2, 'PRW-001', 'Sampo Anjing Oatmeal', 2, 55000, 7),
                (3, 'AKS-001', 'Mainan Bola Karet', 3, 28000, 35),
                (4, 'MKN-002', 'Pakan Kelinci Timothy 500 g', 1, 49000, 4),
                (5, 'AKS-002', 'Mangkuk Stainless 400 ml', 3, 39000, 12),
            ])
            db.executemany('INSERT INTO customers VALUES (%s, %s, %s, %s)', [
                (1, 'Nadia Putri', '081234560101', 'nadia@example.com'),
                (2, 'Raka Pratama', '081234560102', 'raka@example.com'),
                (3, 'Maya Sari', '081234560103', 'maya@example.com'),
            ])

            seed_animals(db)


def seed_animals(db):
    batches = [
        {
            'Kucing': [
                ('KCG-001', 'Kucing Anggora', 1500000, 2),
                ('KCG-002', 'Kucing Persia', 2250000, 1),
                ('KCG-003', 'British Shorthair', 6500000, 1),
            ],
            'Anjing': [
                ('ANJ-001', 'Golden Retriever', 7500000, 1),
                ('ANJ-002', 'Pomeranian', 5200000, 2),
                ('ANJ-003', 'Shih Tzu', 4500000, 0),
            ],
        },
        {
            'Kucing': [
                ('KCG-004', 'Maine Coon', 8000000, 1),
                ('KCG-005', 'Ragdoll', 7000000, 1),
                ('KCG-006', 'Kucing Siam', 2800000, 2),
            ],
            'Anjing': [
                ('ANJ-004', 'Siberian Husky', 6800000, 1),
                ('ANJ-005', 'Beagle', 5500000, 2),
            ],
        },
    ]
    for breeds in batches:
        for category, items in breeds.items():
            db.execute('INSERT INTO categories (name, description) VALUES (%s, %s) ON DUPLICATE KEY UPDATE name = name',
                       (category, f'Pilihan ras {category.lower()} yang tersedia di toko.'))
            category_id = db.execute('SELECT id FROM categories WHERE name = %s', (category,)).fetchone()['id']
            db.executemany(
                'INSERT INTO products (sku, name, category_id, price, stock) VALUES (%s, %s, %s, %s, %s) '
                'ON DUPLICATE KEY UPDATE sku = sku',
                [(sku, name, category_id, price, stock) for sku, name, price, stock in items],
            )


def e(value):
    return escape(str(value), quote=True)


def rupiah(value):
    return 'Rp ' + f'{value:,}'.replace(',', '.')


def page(title, body, stylesheet="style.css"):
    return f'''<!doctype html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | Pawstock</title><link rel="stylesheet" href="/{stylesheet}"></head>
<body>{body}</body></html>'''


def heading(title, description, action=''):
    return f'<header class="heading"><div><h1>{e(title)}</h1><p>{e(description)}</p></div>{action}</header>'


def table(headers, rows):
    head = ''.join(f'<th scope="col">{e(col)}</th>' for col in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{cell}</td>' for cell in row) + '</tr>' for row in rows)
    if not body:
        body = f'<tr><td colspan="{len(headers)}">Belum ada data.</td></tr>'
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


class RequestProblem(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


class Handler(BaseHTTPRequestHandler):
    secure_transport = False
    def do_GET(self):
        self.dispatch()

    def do_POST(self):
        self.dispatch()

    def send(self, status, data='', *, location=None, cookie=None, mime='text/html; charset=utf-8'):
        body = data.encode('utf-8') if isinstance(data, str) else data
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        if location:
            self.send_header('Location', location)
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, to, cookie=None):
        self.send(303, location=to, cookie=cookie)

    def dispatch(self):
        url = urlsplit(self.path)
        if self.command == 'GET' and url.path == '/hero.jpg':
            return self.send(200, (ROOT / 'hero.jpg').read_bytes(), mime='image/jpeg')
        if self.command == 'GET' and url.path in ('/animal-portraits.png', '/supply-photos.png'):
            return self.send(200, (ROOT / url.path[1:]).read_bytes(), mime='image/png')
        if self.command == 'GET' and url.path in ('/style.css', '/store.css'):
            return self.send(200, (ROOT / url.path[1:]).read_text(encoding='utf-8'), mime='text/css; charset=utf-8')
        with closing(connect()) as self.db:
            self.user = None
            self.permissions = set()
            try:
                self.load_session()
                self.query = parse_qs(url.query)
                if self.command == 'POST':
                    origin = self.headers.get('Origin')
                    scheme = 'https' if self.secure_transport else 'http'
                    if (self.headers.get('Sec-Fetch-Site') == 'cross-site' or
                            (origin and origin != f"{scheme}://{self.headers.get('Host')}")):
                        raise RequestProblem(403, 'Formulir harus dikirim dari Pawstock.')
                    length = int(self.headers.get('Content-Length', '0'))
                    if not 0 < length <= 16384:
                        raise RequestProblem(400, 'Ukuran formulir tidak valid.')
                    self.form = parse_qs(self.rfile.read(length).decode(), keep_blank_values=True)
                    if self.user and not hmac.compare_digest(self.field('csrf').encode(), self.user['csrf'].encode()):
                        raise RequestProblem(403, 'Formulir kedaluwarsa. Buka ulang halaman dan coba lagi.')
                self.route(url.path)
            except (ValueError, UnicodeDecodeError):
                self.message(400, 'Permintaan tidak valid.')
            except RequestProblem as problem:
                self.message(problem.status, problem.message)

    def load_session(self):
        cookie = SimpleCookie()
        cookie.load(self.headers.get('Cookie', ''))
        if 'pawstock_session' not in cookie:
            return
        self.user = self.db.execute('''
            SELECT u.id, u.username, r.name AS role, r.id AS role_id, s.token, s.csrf
            FROM sessions s JOIN users u ON u.id = s.user_id JOIN roles r ON r.id = u.role_id
            WHERE s.token = %s AND s.expires > %s
        ''', (cookie['pawstock_session'].value, int(time.time()))).fetchone()
        if self.user:
            self.permissions = {row["permission_code"] for row in self.db.execute(
                'SELECT permission_code FROM role_permissions WHERE role_id = %s', (self.user['role_id'],))}

    def route(self, path):
        if self.command == 'GET' and path in ('/', '/toko'):
            if not self.user:
                return self.redirect('/login')
            is_staff = self.user['role'] != CUSTOMER_ROLE
            return self.send(200, render_store(self.db, self.query, self.user, is_staff))
        if path in ('/login', '/register'):
            if self.user:
                return self.redirect('/')
            return self.account_form(register=path == '/register')
        if not self.user:
            return self.redirect('/login')
        if self.command == 'GET':
            detail = re.fullmatch(r'/katalog/([1-9][0-9]{0,17})', path)
            if detail:
                status, body = render_product_detail(
                    self.db, int(detail[1]), self.user, self.user['role'] != CUSTOMER_ROLE,
                )
                return self.send(status, body)
        if path == '/logout' and self.command == 'POST':
            with self.db:
                self.db.execute('DELETE FROM sessions WHERE token = %s', (self.user['token'],))
            return self.redirect('/login', self.cookie('', 0))
        if self.user['role'] == CUSTOMER_ROLE:
            raise RequestProblem(403, 'Halaman ini memerlukan akun staf.')
        if path == '/staff' and self.command == 'GET':
            return self.dashboard()
        if path == '/access':
            self.require('rbac.manage')
            return self.access()
        match = re.fullmatch(r'/(products|categories|customers)(?:/(new|[1-9][0-9]{0,17})(?:/(edit|delete))?)?', path)
        if match:
            module, record, operation = match.groups()
            if record is None and self.command == 'GET':
                self.require(f'{module}.read')
                return self.list_records(module)
            if record == 'new' and operation is None:
                self.require(f'{module}.create')
                return self.edit_record(module)
            if record != 'new' and operation in ('edit', 'delete'):
                self.require(f"{module}.{'update' if operation == 'edit' else 'delete'}")
                return self.edit_record(module, int(record), operation == 'delete')
        raise RequestProblem(404, 'Halaman tidak ditemukan.')

    def require(self, code):
        if code not in self.permissions:
            raise RequestProblem(403, 'Peran Anda tidak memiliki izin untuk tindakan ini.')

    def field(self, name):
        return self.form.get(name, [''])[0].strip()

    def csrf(self):
        return f'<input type="hidden" name="csrf" value="{e(self.user["csrf"])}">'

    def cookie(self, value, age):
        secure = '; Secure' if self.secure_transport else ''
        return f'pawstock_session={value}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict{secure}'

    def account_form(self, register):
        error = ''
        username = ''
        if self.command == 'POST':
            username = self.field('username').lower()
            password = self.form.get('password', [''])[0]
            if register:
                if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,31}', username):
                    error = 'Gunakan 3–32 karakter untuk nama pengguna: huruf, angka, titik, garis bawah, atau tanda hubung.'
                elif not 8 <= len(password) <= 200:
                    error = 'Kata sandi harus berisi 8–200 karakter.'
                elif password != self.form.get('confirm_password', [''])[0]:
                    error = 'Konfirmasi kata sandi tidak cocok.'
                else:
                    hashed = password_hash(password)
                    try:
                        with self.db:
                            self.db.execute(
                                'INSERT INTO users (username, password_hash, role_id) '
                                'VALUES (%s, %s, (SELECT id FROM roles WHERE name = %s))',
                                (username, hashed, CUSTOMER_ROLE),
                            )
                        return self.redirect('/login?terdaftar=1')
                    except IntegrityError as exc:
                        if exc.errno != 1062:
                            raise
                        error = 'Nama pengguna sudah digunakan.'
            else:
                user = self.db.execute('SELECT * FROM users WHERE username = %s', (username,)).fetchone()
                salt, expected = user['password_hash'].split(':') if user else ('00' * 16, '00' * 32)
                if hmac.compare_digest(digest(password, bytes.fromhex(salt)), expected) and user:
                    return self.start_session(user['id'])
                error = 'Nama pengguna atau kata sandi salah.'
        title = 'Register' if register else 'Login'
        description = 'Buat akun pelanggan Pawstock.' if register else 'Masuk dengan akun pelanggan atau staf.'
        alert = f'<p class="alert" role="alert">{e(error)}</p>' if error else ''
        registered = not register and not error and self.query.get('terdaftar') == ['1']
        notice = '<p class="notice" role="status">Akun berhasil dibuat. Silakan login.</p>' if registered else ''
        autocomplete = 'new-password' if register else 'current-password'
        confirmation = ('<label>Konfirmasi kata sandi<input name="confirm_password" type="password" '
                        'autocomplete="new-password" minlength="8" maxlength="200" required></label>' if register else '')
        username_rules = 'minlength="3" maxlength="32"' if register else 'maxlength="100"'
        password_rules = 'minlength="8"' if register else ''
        active_login = ' aria-current="page"' if not register else ''
        active_register = ' aria-current="page"' if register else ''
        body = f'''<main class="account-card">
<section class="account-intro" aria-label="Pawstock">
<div class="account-intro-copy"><div class="shop-brand"><span aria-hidden="true">🐾</span>Pawstock</div>
<p>Toko hewan dan perlengkapan</p></div>
<img src="/hero.jpg" width="1200" height="800" alt="Kucing Anggora dan anjing Golden Retriever">
</section>
<section class="account-content" aria-labelledby="account-title">
<nav class="account-tabs" aria-label="Akun"><a href="/login"{active_login}>Login</a><a href="/register"{active_register}>Register</a></nav>
<h1 id="account-title">{title}</h1><p>{description}</p>{alert}{notice}
<form class="account-form" method="post">
<label>Nama pengguna<input name="username" autocomplete="username" {username_rules} required autofocus value="{e(username)}"></label>
<label>Kata sandi<input name="password" type="password" autocomplete="{autocomplete}" {password_rules} maxlength="200" required></label>
{confirmation}<button class="primary">{'Daftar' if register else 'Masuk'}</button>
</form></section></main>'''
        status = (422 if register else 401) if error else 200
        self.send(status, page(title, body, 'store.css'))

    def start_session(self, user_id):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.db:
            self.db.execute('DELETE FROM sessions WHERE expires <= %s', (now,))
            self.db.execute('INSERT INTO sessions VALUES (%s, %s, %s, %s)',
                            (token, user_id, secrets.token_urlsafe(32), now + TTL))
        return self.redirect('/', self.cookie(token, TTL))

    def layout(self, title, body, active='', status=200):
        links = [('/staff', 'DB', 'Ringkasan')]
        links.extend((f'/{key}', value[1], value[0]) for key, value in MODULES.items()
                     if f'{key}.read' in self.permissions)
        if 'rbac.manage' in self.permissions:
            links.append(('/access', 'HA', 'Hak Akses'))
        nav = ''.join(f'<a href="{url}" {"aria-current=page" if active == url else ""}>'
                      f'<span>{icon}</span>{name}</a>' for url, icon, name in links)
        shell = f'''<div class="shell"><aside class="sidebar">
<a class="brand" href="/staff"><span>PS</span>Pawstock</a><nav aria-label="Navigasi utama">{nav}<a href="/"><span>TK</span>Lihat toko</a></nav>
<div class="profile"><strong>{e(self.user['username'])}</strong><small>{e(self.user['role'])}</small>
<form method="post" action="/logout">{self.csrf()}<button class="logout">Keluar</button></form></div></aside>
<div class="workspace"><div class="topbar">Sistem Informasi Toko Hewan<span>{e(self.user['role'])}</span></div>
<main class="content">{body}</main></div></div>'''
        self.send(status, page(title, shell))

    def message(self, status, message):
        content = heading(f'Galat {status}', message) + '<a class="button" href="/">Kembali</a>'
        if self.user and self.user['role'] != CUSTOMER_ROLE:
            self.layout(f'Galat {status}', content, status=status)
        else:
            self.send(status, page(f'Galat {status}', f'<main class="content">{content}</main>'))

    def dashboard(self):
        cards = []
        for module, (name, icon, _, _) in MODULES.items():
            if f'{module}.read' in self.permissions:
                total = self.db.execute(f'SELECT COUNT(*) AS total FROM {module}').fetchone()['total']
                cards.append(f'<a class="stat" href="/{module}"><span class="marker">{icon}</span>'
                             f'<span>{name}</span><strong>{total}</strong><small>Buka {name.lower()} →</small></a>')
        body = heading('Ringkasan toko', 'Pantau katalog, kategori, dan pelanggan dari panel toko.')
        body += '<div class="stats">' + ''.join(cards) + '</div>' if cards else '<p>Belum ada modul yang dapat dilihat oleh peran Anda.</p>'
        if 'products.read' in self.permissions:
            low = self.db.execute('SELECT sku, name, stock FROM products WHERE stock <= 7 ORDER BY stock, name').fetchall()
            body += '<section class="panel"><h2>Stok menipis</h2><p>Produk dengan sisa stok 7 unit atau kurang.</p>'
            body += table(['SKU', 'Produk', 'Stok'], [[e(row['sku']), e(row['name']),
                           f'<span class="stock low">{row["stock"]} unit</span>'] for row in low]) + '</section>'
        self.layout('Ringkasan', body, '/staff')

    def list_records(self, module):
        name, _, description, fields = MODULES[module]
        select = ('SELECT p.*, c.name AS category FROM products p JOIN categories c ON c.id = p.category_id ORDER BY p.id DESC'
                  if module == 'products' else f'SELECT * FROM {module} ORDER BY id DESC')
        editable = f'{module}.update' in self.permissions
        deletable = f'{module}.delete' in self.permissions
        rows = []
        for record in self.db.execute(select):
            cells = []
            for key, _ in fields:
                value = record[key]
                if key == 'price':
                    cells.append(rupiah(value))
                elif key == 'stock':
                    cells.append(f'<span class="stock {"low" if value <= 7 else ""}">{value} unit</span>')
                else:
                    cells.append(e((record['category'] if key == 'category_id' else value) or '—'))
            if editable or deletable:
                path = f'/{module}/{record["id"]}'
                links = (f'<a href="{path}/edit">Ubah</a>' if editable else '') + (
                    f'<a class="danger-link" href="{path}/delete">Hapus</a>' if deletable else '')
                cells.append(f'<div class="actions">{links}</div>')
            rows.append(cells)
        action = (f'<a class="button" href="/{module}/new">+ Tambah {name.lower()}</a>'
                  if f'{module}.create' in self.permissions else '')
        headers = [label for _, label in fields] + (['Tindakan'] if editable or deletable else [])
        body = heading(name, description, action) + self.notice()
        body += f'<section class="panel"><h2>Daftar {name.lower()}</h2><p>{len(rows)} data tersimpan</p>{table(headers, rows)}</section>'
        self.layout(name, body, f'/{module}')

    def notice(self):
        notices = {'saved': 'Perubahan berhasil disimpan.', 'deleted': 'Data berhasil dihapus.'}
        message = notices.get(self.query.get('status', [''])[0])
        return f'<p class="notice" role="status">{message}</p>' if message else ''

    def edit_record(self, module, record_id=None, deleting=False):
        name, _, _, fields = MODULES[module]
        record = None
        if record_id is not None:
            record = self.db.execute(f'SELECT * FROM {module} WHERE id = %s', (record_id,)).fetchone()
            if not record:
                raise RequestProblem(404, 'Data tidak ditemukan.')
        back = f'/{module}' if f'{module}.read' in self.permissions else '/staff'
        back_link = f'<a class="secondary button" href="{back}">Batal</a>'
        error = ''
        values = dict(record) if record else {}
        if self.command == 'POST':
            try:
                with self.db:
                    if deleting:
                        result = self.db.execute(f'DELETE FROM {module} WHERE id = %s', (record_id,))
                        if not result.rowcount:
                            raise RequestProblem(404, 'Data tidak ditemukan.')
                    else:
                        values = {key: self.field(key) for key, _ in fields}
                        data = self.validate(module, values)
                        columns = [key for key, _ in fields]
                        if record_id is None:
                            marks = ', '.join('%s' for _ in columns)
                            self.db.execute(f'INSERT INTO {module} ({", ".join(columns)}) VALUES ({marks})', data)
                        else:
                            updates = ', '.join(f'{key} = %s' for key in columns)
                            result = self.db.execute(f'UPDATE {module} SET {updates} WHERE id = %s', (*data, record_id))
                            if not result.rowcount:
                                raise RequestProblem(404, 'Data tidak ditemukan.')
                return self.redirect(back + ('?status=deleted' if deleting else '?status=saved'))
            except IntegrityError as exc:
                if exc.errno in (1451, 1452):
                    error = ('Kategori masih dipakai oleh produk. Pindahkan produk ke kategori lain terlebih dahulu.'
                             if deleting else 'Kategori yang dipilih sudah tidak tersedia.')
                else:
                    error = 'Nama kategori, SKU, atau nomor telepon tersebut sudah digunakan.'
            except ValueError as exc:
                error = str(exc)
        alert = f'<p class="alert" role="alert">{e(error)}</p>' if error else ''
        if deleting:
            title = f'Hapus {name.lower()}'
            inputs = f'<p>Hapus <strong>{e(record["name"])}</strong> dari database?</p>'
            submit = '<button class="danger">Hapus data</button>'
        else:
            title = f'{"Ubah" if record else "Tambah"} {name.lower()}'
            inputs = ''.join(self.input_field(key, label, values.get(key, '')) for key, label in fields)
            submit = '<button>Simpan</button>'
        body = heading(title, 'Konfirmasi penghapusan data.' if deleting else 'Lengkapi informasi berikut.')
        body += f'<form method="post" class="panel editor">{self.csrf()}{alert}{inputs}<div class="form-actions">{back_link}{submit}</div></form>'
        self.layout(title, body, f'/{module}', 422 if error else 200)

    def input_field(self, key, label, value):
        if key == 'category_id':
            options = ['<option value="">Pilih kategori</option>']
            for category in self.db.execute('SELECT id, name FROM categories ORDER BY name'):
                selected = ' selected' if str(value) == str(category['id']) else ''
                options.append(f'<option value="{category["id"]}"{selected}>{e(category["name"])}</option>')
            control = '<select name="category_id" required>' + ''.join(options) + '</select>'
        elif key == 'description':
            control = f'<textarea name="{key}" maxlength="300" rows="3">{e(value)}</textarea>'
        else:
            kind = {'price': 'number', 'stock': 'number', 'email': 'email', 'phone': 'tel'}.get(key, 'text')
            rules = 'min="0" max="1000000000" step="1"' if kind == 'number' else 'maxlength="120"'
            required = '' if key == 'email' else 'required'
            control = f'<input name="{key}" type="{kind}" {rules} {required} value="{e(value)}">'
        return f'<label>{e(label)}{control}</label>'

    def validate(self, module, values):
        result = []
        for key, label in MODULES[module][3]:
            value = values[key]
            if key in ('price', 'stock', 'category_id'):
                minimum = 1 if key == 'category_id' else 0
                if not re.fullmatch(r'[0-9]{1,10}', value) or not minimum <= int(value) <= 1_000_000_000:
                    raise ValueError(f'{label} harus diisi dengan nilai yang valid.')
                value = int(value)
            else:
                if (not value and key not in ('email', 'description')) or len(value) > (300 if key == 'description' else 120):
                    raise ValueError(f'Periksa panjang isian {label.lower()}.')
                if key == 'phone' and not re.fullmatch(r'\+?[0-9]{8,16}', value):
                    raise ValueError('Masukkan 8–16 digit telepon, dengan awalan + jika diperlukan.')
                if key == 'email' and value and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
                    raise ValueError('Format email tidak valid.')
            result.append(value)
        return result

    def access(self):
        role_value = self.field('role') if self.command == 'POST' else self.query.get('role', ['2'])[0]
        if role_value not in ('1', '2', '3'):
            raise RequestProblem(400, 'Peran tidak valid.')
        role = int(role_value)
        if self.command == 'POST':
            if role == 1:
                raise RequestProblem(403, 'Izin Admin dikunci agar akses pengelolaan tetap tersedia.')
            selected = set(self.form.get('permission', []))
            if not selected.issubset(set(PERMISSIONS) - {'rbac.manage'}):
                raise RequestProblem(400, 'Izin yang dipilih tidak valid.')
            for module in MODULES:
                if any(f'{module}.{action}' in selected for action in ('create', 'update', 'delete')) and f'{module}.read' not in selected:
                    raise RequestProblem(422, f'Aktifkan izin Lihat untuk mengelola {MODULES[module][0].lower()}.')
            with self.db:
                self.db.execute('DELETE FROM role_permissions WHERE role_id = %s', (role,))
                self.db.executemany('INSERT INTO role_permissions VALUES (%s, %s)', [(role, code) for code in selected])
            return self.redirect(f'/access?role={role}&status=saved')
        granted = {row["permission_code"] for row in self.db.execute(
            'SELECT permission_code FROM role_permissions WHERE role_id = %s', (role,))}
        tabs = ''.join(f'<a href="/access?role={i}" {"aria-current=page" if i == role else ""}>{e(label)}</a>'
                       for i, label in ROLES.items())
        rows = []
        for module, (label, _, _, _) in MODULES.items():
            row = [f'<strong>{e(label)}</strong>']
            for action, action_label in ACTIONS.items():
                code = f'{module}.{action}'
                checked = 'checked' if code in granted else ''
                disabled = 'disabled' if role == 1 else ''
                row.append(f'<input type="checkbox" name="permission" value="{code}" '
                           f'aria-label="{e(action_label + " " + label)}" {checked} {disabled}>')
            rows.append(row)
        save = '<button>Simpan izin</button>' if role != 1 else ''
        body = heading('Hak Akses', 'Atur izin per modul untuk setiap peran di toko.') + self.notice()
        body += f'''<section class="panel"><nav class="tabs" aria-label="Peran">{tabs}</nav>
<h2>Izin {e(ROLES[role])}</h2><p>Admin memegang izin pengelolaan RBAC. Izin Admin dikunci.</p>
<form method="post" action="/access">{self.csrf()}<input type="hidden" name="role" value="{role}">
{table(['Modul', *ACTIONS.values()], rows)}<div class="form-actions">{save}</div></form></section>'''
        self.layout('Hak Akses', body, '/access')


def main():
    parser = argparse.ArgumentParser(description='Jalankan Pawstock di komputer lokal.')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    initialize()
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        print(f'Pawstock: http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
