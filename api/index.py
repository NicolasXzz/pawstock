import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from app import Handler, heading, page
from database import connection_settings
from mysql.connector import Error


class handler(Handler):
    secure_transport = True

    def dispatch(self):
        url = urlsplit(self.path)
        if url.path in ('/api/index', '/api/index.py'):
            params = parse_qsl(url.query, keep_blank_values=True)
            original = next((value for name, value in params if name == '__pawstock_path'), '')
            if not re.fullmatch(r'/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]*', original):
                return self.send(404)
            query = urlencode([(name, value) for name, value in params if name != '__pawstock_path'])
            self.path = original + ('?' + query if query else '')

        assets = ('/hero.jpg', '/store.css', '/style.css', '/animal-portraits.png', '/supply-photos.png')
        if urlsplit(self.path).path in assets:
            return super().dispatch()
        settings = connection_settings()
        if not all(settings[key] for key in ('host', 'user', 'password')):
            return self.database_unavailable()
        try:
            return super().dispatch()
        except Error as error:
            self.log_error('MySQL request failed: %s', error.errno)
            return self.database_unavailable()

    def database_unavailable(self):
        body = heading('Pawstock belum tersedia', 'Koneksi ke database MySQL sedang tidak tersedia.')
        return self.send(503, page('Pawstock belum tersedia', f'<main class="content">{body}</main>'))
