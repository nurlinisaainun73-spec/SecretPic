# SecretPic – Steganografi Pesan pada Gambar PNG

SecretPic menyembunyikan pesan teks di dalam gambar PNG memakai teknik **LSB (Least Significant Bit)**, lengkap dengan perlindungan password opsional. Gambar hasilnya terlihat sama seperti aslinya, tetapi menyimpan pesan rahasia yang hanya bisa dibaca lewat SecretPic.

Dibuat hanya dengan modul bawaan Python, jadi **tidak perlu `pip install`** apa pun.

## Fitur

- Sisipkan pesan teks ke dalam gambar PNG
- Baca kembali pesan dari gambar hasil
- Password opsional (minimal 4 karakter) dengan enkripsi
- Cek kapasitas pesan otomatis sesuai ukuran gambar
- Tampilan web bertema "Dosir Rahasia"
- Berjalan lokal, gambar tidak dikirim ke server luar

## Cara Menjalankan

Syarat: Python 3.8 atau lebih baru.

1. Clone repository ini

        git clone https://github.com/nurlinisaainun73-spec/SecretPic.git
        cd SecretPic

2. Jalankan aplikasi

        python app.py

3. Browser terbuka otomatis. Jika tidak, buka http://localhost:8501

## Struktur Proyek

| File | Fungsi |
|------|--------|
| `app.py` | Server lokal (`http.server`) dan API |
| `index.html` | Tampilan web (HTML/CSS/JS) |
| `lsb.py` | Logika LSB dan password (`hashlib`, `hmac`) |
| `pngio.py` | Pembaca/penulis PNG manual (`struct`, `zlib`) |

## Cara Kerja Singkat

1. Gambar PNG dibaca dan diubah menjadi data piksel RGB.
2. Pesan diubah menjadi bit, lalu disimpan pada bit paling akhir (LSB) tiap warna piksel, sehingga perubahan tidak terlihat mata.
3. Data piksel ditulis kembali menjadi file PNG baru.
4. Saat dibaca, bit LSB dikumpulkan lagi menjadi pesan asli.

## Password

Opsional. Saat menyisipkan, isi kolom password; saat membaca, isi password yang sama.

- Kunci diturunkan dengan PBKDF2-HMAC-SHA256 dan salt acak
- Pesan dienkripsi dengan keystream SHAKE-256
- Tag HMAC-SHA256 memastikan password yang salah ditolak
- Password menambah 48 byte pada data tersembunyi

## Batasan

- PNG interlaced (Adam7) tidak didukung
- Transparansi (alfa) dibuang, hasil selalu RGB 8-bit
- Maksimal 10 MB dan 25 megapiksel
- Font Lora dimuat dari Google Fonts (butuh internet, jika offline memakai font serif bawaan)

## Teknologi

Python 3 (standard library), HTML, CSS, JavaScript.
