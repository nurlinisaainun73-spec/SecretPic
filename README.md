# SecretPic

Steganografi pesan teks pada PNG (LSB) dengan fitur password. Tanpa library luar:
hanya modul bawaan Python 3.8+ (tidak perlu `pip install`, tidak perlu Streamlit/Pillow).

Jalankan (Windows / Linux / macOS):

    python app.py

Browser terbuka otomatis; jika tidak, buka http://localhost:8501 (hanya bisa diakses dari komputer sendiri).

## Struktur

- `app.py`    server lokal (`http.server`) + API
- `index.html` tampilan tema "Dosir Rahasia" (HTML/CSS/JS)
- `lsb.py`    logika LSB + password (hashlib, hmac)
- `pngio.py`  pembaca/penulis PNG manual (struct, zlib)

## Password

Opsional. Saat menyisipkan, isi kolom password (min. 4 karakter); saat membaca, isi password yang sama.
Kunci diturunkan dengan PBKDF2-HMAC-SHA256 + salt acak, pesan dienkripsi dengan keystream SHAKE-256,
dan tag HMAC-SHA256 memastikan password salah ditolak. Password menambah 48 byte pada data tersembunyi.
Gambar hasil versi lama (tanpa password) tetap bisa dibaca.

## Batasan

PNG interlaced (Adam7) tidak didukung; alfa/transparansi dibuang (hasil selalu RGB 8-bit), maks 10 MB dan 25 megapiksel.
Font Lora dimuat dari Google Fonts (butuh internet; tanpa internet otomatis memakai font serif bawaan).
