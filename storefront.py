import os
from html import escape
from urllib.parse import urlencode, urlsplit


def e(value):
    return escape(str(value), quote=True)


def safe_link(key):
    url = os.environ.get(key, '').strip()
    parsed = urlsplit(url)
    return url if parsed.scheme == 'https' and parsed.hostname else ''


def product_icon(category):
    return {'Kucing': '🐈', 'Anjing': '🐕', 'Makanan': '🥣', 'Perawatan': '🫧', 'Aksesori': '🎾'}.get(category, '🐾')


def format_price(price):
    return 'Rp ' + f'{price:,}'.replace(',', '.')


def render_store(db, query, user, is_staff):
    categories = db.execute('SELECT id, name FROM categories ORDER BY name').fetchall()
    category = query.get('kategori', [''])[0]
    search = query.get('cari', [''])[0].strip()[:120]
    links = []
    for key, label in [('PAWSTOCK_WHATSAPP_URL', 'WhatsApp'), ('PAWSTOCK_SHOPEE_URL', 'Shopee'),
                       ('PAWSTOCK_MAP_URL', 'Petunjuk arah')]:
        url = safe_link(key)
        if url:
            links.append(f'<a class="outline" href="{e(url)}">{label} ↗</a>')

    options = ['<option value="">Semua kategori</option>']
    for row in categories:
        selected = ' selected' if category == str(row['id']) else ''
        options.append(f'<option value="{row["id"]}"{selected}>{e(row["name"])}</option>')
    rows = db.execute('''
        SELECT p.id, p.sku, p.name, p.price, p.stock, c.name AS category
        FROM products AS p JOIN categories AS c ON c.id = p.category_id
        WHERE (%s = '' OR CAST(c.id AS CHAR) = %s)
          AND (%s = '' OR instr(lower(p.name), lower(%s)) > 0
                      OR instr(lower(c.name), lower(%s)) > 0)
        ORDER BY CASE c.name WHEN 'Kucing' THEN 0 WHEN 'Anjing' THEN 1 ELSE 2 END, p.id
    ''', (category, category, search, search, search))
    cards = []
    for row in rows:
        visual = catalog_image(row, decorative=True)
        if not visual:
            visual = f'<div class="catalog-icon" aria-hidden="true">{product_icon(row["category"])}</div>'
        state = 'Tersedia' if row['stock'] else 'Stok habis'
        price = format_price(row['price'])
        cards.append(f'''<a class="catalog-card" href="/katalog/{row["id"]}">
  {visual}
  <span class="category">{e(row['category'])}</span><h3>{e(row['name'])}</h3>
  <div class="card-bottom"><strong>{price}</strong><span class="availability {'sold' if not row['stock'] else ''}">{state}</span></div>
</a>''')
    listing = ''.join(cards) if cards else '<p class="empty">Tidak ada hasil. <a href="/#katalog">Lihat semua produk</a>.</p>'
    chips = []
    for row in categories:
        href = '/?' + urlencode({'kategori': row['id']}) + '#katalog'
        current = ' aria-current="true"' if category == str(row['id']) else ''
        chips.append(f'<a href="{e(href)}"{current}>{e(row["name"])}</a>')
    hours = os.environ.get('PAWSTOCK_HOURS', '').strip()
    address = os.environ.get('PAWSTOCK_ADDRESS', '').strip()
    details = []
    if hours:
        details.append(f'<div><h3>Jam buka</h3><p>{e(hours)}</p></div>')
    if address:
        details.append(f'<div><h3>Lokasi</h3><p>{e(address)}</p></div>')
    info = ('<section id="info" class="shop-info"><h2>Informasi toko</h2>' + ''.join(details + links) + '</section>'
            if details or links else '')
    info_link = '<a href="#info">Informasi toko</a>' if info else ''
    body = f'''
<section class="hero">
  <div class="hero-copy"><h1>Temukan sahabat berbulu Anda.</h1>
  <p>Kenali pilihan ras kucing dan anjing, lalu temukan pakan, mainan, dan perlengkapan perawatannya.</p>
  <a class="primary" href="#katalog">Jelajahi katalog ↓</a></div>
  <img src="/hero.jpg" width="1200" height="800" alt="Ilustrasi kucing berbulu putih dan anjing Golden Retriever">
</section>
<section id="katalog" class="catalog">
  <div class="section-title"><div><h2>Katalog Pawstock</h2><p>Lihat pilihan hewan peliharaan dan perlengkapannya.</p></div></div>
  <nav class="chips" aria-label="Kategori katalog">{''.join(chips)}</nav>
  <form class="search" action="/#katalog">
    <label>Cari di katalog<input name="cari" maxlength="120" type="search" value="{e(search)}" placeholder="Contoh: Anggora"></label>
    <label>Kategori<select name="kategori">{''.join(options)}</select></label>
    <button class="primary">Cari</button>
  </form>
  <div class="catalog-grid">{listing}</div>
</section>
{info}
'''
    return store_page('Katalog Toko Hewan', body, user, is_staff, info_link)


def store_page(title, body, user, is_staff, info_link=''):
    if user:
        panel = '<a class="outline" href="/staff">Panel staf</a>' if is_staff else ''
        account = f'''{panel}<span class="account-name">{e(user['username'])}</span>
<form method="post" action="/logout"><input name="csrf" type="hidden" value="{e(user['csrf'])}">
<button class="outline">Keluar</button></form>'''
    else:
        account = '<a class="outline" href="/login">Login</a><a class="primary" href="/register">Register</a>'
    return f'''<!doctype html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} | Pawstock</title><link rel="stylesheet" href="/store.css"></head><body>
<header class="shop-header"><div class="wrap header-inner">
<a class="shop-brand" href="/"><span aria-hidden="true">🐾</span>Pawstock</a>
<nav aria-label="Navigasi toko"><a href="/#katalog">Katalog</a>{info_link}{account}</nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="shop-footer"><div class="wrap"><strong>Pawstock</strong><small>Katalog demo. Harga dan ketersediaan menggunakan data contoh.</small></div></footer>
</body></html>'''

    

# Positions in animal-portraits.png, from left to right and top to bottom.
PORTRAIT_SKUS = (
    'KCG-001', 'KCG-002', 'KCG-003', 'KCG-004',
    'KCG-005', 'KCG-006', 'ANJ-001', 'ANJ-002',
    'ANJ-003', 'ANJ-004', 'ANJ-005',
)


# Positions in supply-photos.png, from left to right and top to bottom.
SUPPLY_SKUS = ('MKN-001', 'PRW-001', 'AKS-001', 'MKN-002', 'AKS-002')


def catalog_image(product, *, decorative=False):
    sku = product['sku'].upper()
    if sku in PORTRAIT_SKUS:
        classes = f'animal-portrait portrait-{PORTRAIT_SKUS.index(sku) + 1}'
    elif sku in SUPPLY_SKUS:
        classes = f'supply-photo supply-{SUPPLY_SKUS.index(sku) + 1}'
    else:
        return ''
    accessibility = ('aria-hidden="true"' if decorative else
                     f'role="img" aria-label="Ilustrasi {e(product["name"])}"')
    return f'<div class="catalog-image {classes}" {accessibility}></div>'


def product_detail_visual(product):
    visual = catalog_image(product)
    if visual:
        return f'''<figure class="product-detail-figure">
{visual}
<figcaption>Ilustrasi katalog</figcaption>
</figure>'''
    return f'<div class="product-detail-icon" aria-hidden="true">{product_icon(product["category"])}</div>'


def render_product_detail(db, product_id, user, is_staff):
    product = db.execute('''
        SELECT p.name, p.sku, p.price, p.stock, c.name AS category, c.description
        FROM products AS p JOIN categories AS c ON c.id = p.category_id
        WHERE p.id = %s
    ''', (product_id,)).fetchone()
    if product is None:
        body = '''<section class="product-detail"><h1>Produk tidak ditemukan</h1>
<a class="outline" href="/#katalog">Kembali ke katalog</a></section>'''
        return 404, store_page('Produk tidak ditemukan', body, user, is_staff)

    category = product['category']
    stock = product['stock']
    availability = f'Tersedia · {stock} unit' if stock else 'Stok habis'
    description = (f'<div><dt>Tentang kategori</dt><dd>{e(product["description"])}</dd></div>'
                   if product['description'] else '')
    body = f'''<section class="product-detail">
<a class="outline" href="/#katalog">← Kembali ke katalog</a>
<div class="product-detail-card">
  {product_detail_visual(product)}
  <div class="product-detail-content">
    <span class="category">{e(category)}</span>
    <h1>{e(product['name'])}</h1>
    <p class="product-price">{format_price(product['price'])}</p>
    <dl class="product-facts">
      <div><dt>Kode produk (SKU)</dt><dd>{e(product['sku'])}</dd></div>
      <div><dt>Ketersediaan</dt><dd><span class="availability {'sold' if not stock else ''}">{availability}</span></dd></div>
      {description}
    </dl>
  </div>
</div>
</section>'''
    return 200, store_page(product['name'], body, user, is_staff)
