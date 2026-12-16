# Pawstock

Pawstock adalah sistem informasi lokal untuk mengelola kategori, produk, stok, dan kontak pelanggan toko hewan peliharaan. Aplikasi menggunakan Python dan MySQL, melalui MySQL Connector/Python.

## Menjalankan aplikasi

1. Instal dependensi dengan `python -m pip install -r pawstock/requirements.txt`.
2. Buat database kosong `pawstock` di MySQL. Untuk data demo, impor `Pawstock-MySQL.sql` melalui tab **Import** di phpMyAdmin atau jalankan skrip di MySQL Workbench. Skrip tersebut membuat database dan mengisi data demo. Aplikasi juga menyiapkan tabel dan data demo jika database yang dipilih masih kosong.
3. Atur koneksi dengan variabel lingkungan berikut bila nilai default berbeda, lalu jalankan `python pawstock/app.py`.
4. Buka [Pawstock](http://127.0.0.1:8765).
5. Halaman awal menampilkan **Login** dan **Register**. Gunakan akun demo staf untuk masuk. Setelah login, pilih **Panel staf** dari menu atas. Kata sandi ketiganya adalah `Pawstock123!`.

| Akun | Peran | Izin awal |
| --- | --- | --- |
| `admin` | Admin | CRUD produk, kategori, pelanggan, dan pengelolaan RBAC |
| `gudang` | Staf Gudang | CRUD produk dan kategori |
| `kasir` | Kasir | Lihat produk dan kategori, serta lihat, tambah, dan ubah pelanggan |

| Variabel koneksi | Default |
| --- | --- |
| `PAWSTOCK_DB_HOST` | `127.0.0.1` |
| `PAWSTOCK_DB_PORT` | `3306` |
| `PAWSTOCK_DB_NAME` | `pawstock` |
| `PAWSTOCK_DB_USER` | `root` |
| `PAWSTOCK_DB_PASSWORD` | Kosong untuk instalasi lokal yang belum memiliki kata sandi |

Gunakan nama pengguna dan kata sandi server database setempat. Pada komputer pengembangan ini, instance lokal yang dipakai Pawstock berjalan di port `3307`. Di PowerShell, jalankan `$env:PAWSTOCK_DB_PORT='3307'` sebelum menyalakan aplikasi.

Untuk memindahkan data lama, buat database MySQL kosong, atur koneksi, lalu jalankan `python pawstock/migrate_sqlite.py "C:/lokasi/cadangan/pawstock.sqlite3"` sebelum menyalakan aplikasi. Migrasi menyalin akun, peran, izin, kategori, produk, dan pelanggan. Pengguna masuk kembali setelah migrasi. File SQLite sumber dibuka dalam mode baca saja.

## Pengelolaan hak akses

Dari akun Admin, buka **Hak Akses**, pilih **Staf Gudang** atau **Kasir**, centang tindakan yang diizinkan, lalu klik **Simpan izin**. Izin Lihat diperlukan untuk mengaktifkan Tambah, Ubah, atau Hapus dalam modul yang sama. Perubahan berlaku pada permintaan berikutnya, termasuk untuk sesi yang sedang aktif. Akun demo memakai satu peran per akun. Izin Admin dikunci untuk menjaga akses pengelolaan.

[Dokumentasi Word](Dokumentasi%20Pawstock.docx) mencakup panduan fitur, tangkapan layar, matriks izin awal, dan struktur database. Definisi tabel yang dijalankan aplikasi tersedia di [schema.sql](schema.sql). Aplikasi dan akun bawaan disiapkan untuk demonstrasi lokal.

## Halaman toko untuk pengunjung

Alamat utama membuka halaman Login saat sesi belum aktif. Setelah masuk, katalog tampil di alamat utama dan di [halaman toko](http://127.0.0.1:8765/toko). Pilih kategori Kucing atau Anjing, atau cari nama ras. Klik kartu untuk melihat detail harga, kode produk, kategori, dan ketersediaan. Harga dan status ketersediaan diambil dari modul Produk. Data demo berisi sebelas ras dalam kategori Kucing dan Anjing.

Pilih **Register** di halaman awal untuk membuat akun **Pelanggan**, lalu masuk untuk melihat katalog. Akun staf dapat membuka [Panel staf](http://127.0.0.1:8765/staff), lalu memilih **Lihat toko** untuk kembali ke katalog.

Atur variabel lingkungan berikut sebelum menjalankan aplikasi untuk menampilkan informasi dan kanal kontak toko.

| Variabel | Isi |
| --- | --- |
| `PAWSTOCK_HOURS` | Jam operasional toko |
| `PAWSTOCK_ADDRESS` | Alamat toko |
| `PAWSTOCK_WHATSAPP_URL` | Tautan HTTPS WhatsApp |
| `PAWSTOCK_SHOPEE_URL` | Tautan HTTPS toko Shopee |
| `PAWSTOCK_MAP_URL` | Tautan HTTPS petunjuk arah |

