"""Mesin steganografi LSB untuk SecretPic, dengan fitur password (tanpa library luar).

Hanya modul bawaan Python: hashlib (PBKDF2, SHAKE-256), hmac, os, plus pngio.py buatan
sendiri untuk membaca/menulis PNG. Logika LSB ditulis manual dengan operasi bit.

Format data yang disisipkan (bit paling kiri lebih dulu, ke LSB tiap byte RGB berurutan):
  4 byte  penanda  "SPIC" = tanpa password, "SPIP" = dengan password
  4 byte  panjang isi (big-endian)
  N byte  isi:
            tanpa password : pesan UTF-8
            dengan password: salt (16) + tag HMAC (32) + pesan terenkripsi

Cara kerja password:
  1. Kunci diturunkan dari password + salt acak memakai PBKDF2-HMAC-SHA256.
     Hasilnya 64 byte: 32 byte kunci enkripsi, 32 byte kunci autentikasi.
  2. Pesan di-XOR dengan keystream dari SHAKE-256(kunci enkripsi + salt).
  3. Tag HMAC-SHA256 dihitung atas salt + pesan terenkripsi. Saat membuka, tag dicek
     dulu: jika password salah (atau data diubah) tag tidak cocok, pesan tidak dibuka.
"""
import hashlib
import hmac
import os

import pngio

MAGIC_PLAIN = b"SPIC"     # penanda: tanpa password
MAGIC_PASS = b"SPIP"      # penanda: dengan password
HEADER_BYTES = 8          # 4 byte penanda + 4 byte panjang
SALT_BYTES = 16
TAG_BYTES = 32
PASS_OVERHEAD = SALT_BYTES + TAG_BYTES
KDF_ITERATIONS = 200_000


class SecretPicError(Exception):
    """Kesalahan yang aman ditampilkan langsung ke pengguna."""


class PasswordRequired(SecretPicError):
    """Pesan terkunci, tetapi password belum diisi."""


# ---------------------------------------------------------------- validasi
def load_png(raw: bytes, max_mb: int = 10):
    """Validasi lalu decode PNG -> (lebar, tinggi, bytearray RGB datar)."""
    if not raw:
        raise SecretPicError("File kosong.")
    if len(raw) > max_mb * 1024 * 1024:
        raise SecretPicError(f"File melebihi batas {max_mb} MB.")
    try:
        return pngio.decode(raw)
    except pngio.PngError as e:
        raise SecretPicError(str(e))


def capacity_bytes(w: int, h: int, with_password: bool = False) -> int:
    """Kapasitas pesan maksimum (byte) = (lebar x tinggi x 3) // 8 - 8 (- 48 jika password)."""
    cap = (w * h * 3) // 8 - HEADER_BYTES
    if with_password:
        cap -= PASS_OVERHEAD
    return max(cap, 0)


# ------------------------------------------------------------ angka <-> byte
def int_to_4_bytes(n: int) -> bytes:
    """Angka -> 4 byte (big-endian)."""
    return bytes([(n >> 24) & 0xFF, (n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])


def bytes4_to_int(b: bytes) -> int:
    """4 byte -> angka (kebalikan int_to_4_bytes)."""
    return (b[0] << 24) | (b[1] << 16) | (b[2] << 8) | b[3]


# ------------------------------------------------------------ password
def _derive_keys(password: str, salt: bytes):
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, KDF_ITERATIONS, 64)
    return key[:32], key[32:]                     # (kunci enkripsi, kunci autentikasi)


def _xor(data: bytes, stream: bytes) -> bytes:
    n = len(data)
    return (int.from_bytes(data, "big") ^ int.from_bytes(stream, "big")).to_bytes(n, "big")


def encrypt(plain: bytes, password: str) -> bytes:
    salt = os.urandom(SALT_BYTES)
    enc_key, mac_key = _derive_keys(password, salt)
    cipher = _xor(plain, hashlib.shake_256(enc_key + salt).digest(len(plain)))
    tag = hmac.new(mac_key, salt + cipher, hashlib.sha256).digest()
    return salt + tag + cipher


def decrypt(blob: bytes, password: str) -> bytes:
    if len(blob) < PASS_OVERHEAD:
        raise SecretPicError("Data terkunci rusak.")
    salt, tag, cipher = blob[:SALT_BYTES], blob[SALT_BYTES:PASS_OVERHEAD], blob[PASS_OVERHEAD:]
    enc_key, mac_key = _derive_keys(password, salt)
    expected = hmac.new(mac_key, salt + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise SecretPicError("Password salah, atau gambar sudah diubah/terkompres.")
    return _xor(cipher, hashlib.shake_256(enc_key + salt).digest(len(cipher)))


# ------------------------------------------------- baca/tulis LSB (byte RGB)
def _write_bytes(rgb: bytearray, data: bytes) -> None:
    """Tulis tiap bit data (MSB dulu) ke LSB byte RGB ke-0, ke-1, ke-2, ..."""
    i = 0
    for byte in data:
        for k in range(7, -1, -1):                # k = 7,6,...,0
            rgb[i] = (rgb[i] & 0xFE) | ((byte >> k) & 1)   # kosongkan LSB, isi bit pesan
            i += 1


def _read_bytes(rgb: bytearray, start_byte: int, count: int) -> bytes:
    """Baca `count` byte data, dimulai dari byte data ke-`start_byte`."""
    out = bytearray()
    i = start_byte * 8
    for _ in range(count):
        value = 0
        for _ in range(8):
            value = (value << 1) | (rgb[i] & 1)  # geser kiri 1, tempel bit LSB
            i += 1
        out.append(value)
    return bytes(out)


# ---------------------------------------------------------------- HIDE
def hide(w: int, h: int, rgb: bytearray, message: str, password: str = "") -> bytes:
    if not message:
        raise SecretPicError("Pesan masih kosong. Isi pesan terlebih dahulu.")
    payload = message.encode("utf-8")
    if password:
        payload = encrypt(payload, password)
        magic = MAGIC_PASS
    else:
        magic = MAGIC_PLAIN
    cap = (w * h * 3) // 8 - HEADER_BYTES
    if len(payload) > cap:                        # dicek dalam BYTE, bukan karakter
        raise SecretPicError(
            f"Pesan terlalu panjang: {len(payload)} byte (termasuk data password), "
            f"kapasitas gambar {max(cap, 0)} byte."
        )
    data = magic + int_to_4_bytes(len(payload)) + payload
    out = bytearray(rgb)                          # jangan ubah gambar asli
    _write_bytes(out, data)
    return pngio.encode(w, h, out)


# ------------------------------------------------------------- EXTRACT
def extract(w: int, h: int, rgb: bytearray, password: str = "") -> str:
    total_bits = w * h * 3
    if total_bits < HEADER_BYTES * 8:
        raise SecretPicError("Gambar terlalu kecil untuk memuat pesan SecretPic.")
    header = _read_bytes(rgb, 0, HEADER_BYTES)
    magic = header[:4]
    if magic not in (MAGIC_PLAIN, MAGIC_PASS):
        raise SecretPicError(
            "Pesan SecretPic tidak ditemukan. Gambar mungkin bukan hasil SecretPic, "
            "atau sudah terkompres/diubah."
        )
    length = bytes4_to_int(header[4:8])
    if (HEADER_BYTES + length) * 8 > total_bits:
        raise SecretPicError("Panjang pesan tersimpan tidak masuk akal. Data rusak.")
    body = _read_bytes(rgb, HEADER_BYTES, length)
    if magic == MAGIC_PASS:
        if not password:
            raise PasswordRequired("Pesan ini dikunci. Masukkan password untuk membukanya.")
        body = decrypt(body, password)
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        raise SecretPicError("Data ditemukan tetapi tidak dapat dibaca sebagai teks UTF-8.")
