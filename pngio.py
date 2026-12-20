"""Pembaca dan penulis PNG manual untuk SecretPic (tanpa Pillow).

Hanya memakai modul bawaan Python: struct (membaca/menulis angka biner) dan zlib
(kompresi/dekompresi data piksel + CRC32). Struktur PNG, penyaringan baris (filter),
dan konversi ke RGB ditulis sendiri di file ini.

decode(raw)          -> (lebar, tinggi, bytearray RGB datar: R,G,B,R,G,B,...)
encode(w, h, rgb)    -> bytes PNG (RGB 8-bit)
"""
import struct
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_PIXELS = 25_000_000

# tipe warna -> jumlah kanal per piksel, dan kedalaman bit yang sah
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
VALID_DEPTH = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}


class PngError(Exception):
    """File PNG tidak valid / tidak didukung (pesan aman ditampilkan)."""


# ------------------------------------------------------------------ chunk
def _chunks(raw: bytes):
    """Iterasi chunk PNG: 4 byte panjang, 4 byte tipe, data, 4 byte CRC."""
    pos = 8
    while pos + 12 <= len(raw):
        length, ctype = struct.unpack(">I4s", raw[pos:pos + 8])
        data = raw[pos + 8:pos + 8 + length]
        crc_bytes = raw[pos + 8 + length:pos + 12 + length]
        if len(data) != length or len(crc_bytes) != 4:
            raise PngError("File PNG terpotong atau rusak.")
        if zlib.crc32(ctype + data) & 0xFFFFFFFF != struct.unpack(">I", crc_bytes)[0]:
            raise PngError("File PNG rusak (CRC tidak cocok).")
        yield ctype, data
        if ctype == b"IEND":
            return
        pos += 12 + length


def _chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


# ------------------------------------------------------------ unfilter baris
def _unfilter(ft: int, row: bytearray, prev: bytearray, bpp: int) -> None:
    """Balikkan filter PNG (0-4) pada satu baris, langsung di tempat."""
    n = len(row)
    if ft == 0:                                   # None
        return
    if ft == 1:                                   # Sub
        for i in range(bpp, n):
            row[i] = (row[i] + row[i - bpp]) & 255
    elif ft == 2:                                 # Up
        for i in range(n):
            row[i] = (row[i] + prev[i]) & 255
    elif ft == 3:                                 # Average
        for i in range(n):
            a = row[i - bpp] if i >= bpp else 0
            row[i] = (row[i] + ((a + prev[i]) >> 1)) & 255
    elif ft == 4:                                 # Paeth
        for i in range(n):
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            if pa <= pb and pa <= pc:
                pr = a
            elif pb <= pc:
                pr = b
            else:
                pr = c
            row[i] = (row[i] + pr) & 255
    else:
        raise PngError("Filter baris PNG tidak dikenal. File rusak.")


# ------------------------------------------------------------- baris -> RGB
def _samples(row: bytearray, depth: int, w: int) -> list:
    """Pecah baris ber-bit kecil (1/2/4 bit) menjadi daftar nilai sampel."""
    mask = (1 << depth) - 1
    out = []
    for x in range(w):
        bitpos = x * depth
        shift = 8 - depth - (bitpos & 7)
        out.append((row[bitpos >> 3] >> shift) & mask)
    return out


def _row_to_rgb(row, w, ctype, depth, pal) -> bytearray:
    rgb = bytearray(w * 3)
    if ctype == 2:                                # RGB
        px = row if depth == 8 else row[0::2]     # 16-bit: ambil byte tinggi
        return bytearray(px[:w * 3])
    if ctype == 6:                                # RGBA, alfa dibuang
        px = row if depth == 8 else row[0::2]
        rgb[0::3], rgb[1::3], rgb[2::3] = px[0::4], px[1::4], px[2::4]
        return rgb
    if ctype == 3:                                # palet
        idx = row[:w] if depth == 8 else _samples(row, depth, w)
        try:
            return bytearray(b"".join(pal[i] for i in idx))
        except IndexError:
            raise PngError("Indeks palet PNG tidak valid.")
    if ctype == 4:                                # abu-abu + alfa
        g = row[0::2] if depth == 8 else row[0::4]
    elif depth == 8:                              # abu-abu 8-bit
        g = row
    elif depth == 16:
        g = row[0::2]
    else:                                         # abu-abu 1/2/4 bit -> skala 0..255
        scale = 255 // ((1 << depth) - 1)
        g = bytearray(s * scale for s in _samples(row, depth, w))
    g = g[:w]
    rgb[0::3], rgb[1::3], rgb[2::3] = g, g, g
    return rgb


# ------------------------------------------------------------------ DECODE
def decode(raw: bytes, max_pixels: int = MAX_PIXELS):
    if raw[:8] != SIGNATURE:
        raise PngError("File bukan PNG yang valid.")
    ihdr, plte, idat = None, b"", bytearray()
    for ctype, data in _chunks(raw):
        if ctype == b"IHDR":
            ihdr = data
        elif ctype == b"PLTE":
            plte = data
        elif ctype == b"IDAT":
            idat += data
    if ihdr is None or len(ihdr) != 13 or not idat:
        raise PngError("Struktur PNG rusak.")

    w, h, depth, ctype, comp, filt, interlace = struct.unpack(">IIBBBBB", ihdr)
    if ctype not in CHANNELS or depth not in VALID_DEPTH[ctype] or comp or filt:
        raise PngError("Jenis PNG tidak didukung.")
    if interlace:
        raise PngError("PNG interlaced (Adam7) belum didukung. Simpan ulang tanpa interlace.")
    if w == 0 or h == 0:
        raise PngError("Ukuran gambar tidak valid.")
    if w * h > max_pixels:
        raise PngError(f"Gambar terlalu besar (maks {max_pixels // 1_000_000} megapiksel).")
    if ctype == 3 and not plte:
        raise PngError("Palet PNG tidak ditemukan.")

    bits_pp = CHANNELS[ctype] * depth
    bpp = max(1, bits_pp // 8)                    # byte per piksel (untuk filter)
    stride = (w * bits_pp + 7) // 8               # byte per baris
    expected = h * (stride + 1)                   # +1 = byte tipe filter tiap baris

    try:
        data = zlib.decompressobj().decompress(bytes(idat), expected + 1)
    except zlib.error:
        raise PngError("Data piksel PNG rusak.")
    if len(data) != expected:
        raise PngError("Data piksel PNG rusak atau ukurannya tidak sesuai.")

    pal = [plte[i:i + 3] for i in range(0, len(plte) - 2, 3)]
    rgb = bytearray()
    prev = bytearray(stride)
    pos = 0
    for _ in range(h):
        ft = data[pos]
        row = bytearray(data[pos + 1:pos + 1 + stride])
        pos += stride + 1
        _unfilter(ft, row, prev, bpp)
        rgb += _row_to_rgb(row, w, ctype, depth, pal)
        prev = row
    return w, h, rgb


# ------------------------------------------------------------------ ENCODE
def encode(w: int, h: int, rgb) -> bytes:
    """Tulis PNG RGB 8-bit (tanpa filter, kompresi zlib)."""
    stride = w * 3
    raw = bytearray()
    for y in range(h):
        raw.append(0)                             # tipe filter 0 (None)
        raw += rgb[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (SIGNATURE + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + _chunk(b"IEND", b""))
