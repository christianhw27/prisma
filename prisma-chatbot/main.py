import asyncio
from functools import lru_cache
import io
import os
import re
import socket
import time
from typing import Optional

import httpx
import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import types
from PIL import Image
from pydantic import BaseModel, Field
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

import defi_pedagogi as pedagogi

try:
    from Sastrawi.Stemmer.StemmerFactory import StemmerFactory
    _sastrawi_stemmer = StemmerFactory().create_stemmer()
except Exception:
    _sastrawi_stemmer = None

# ── Paksa IPv4 agar koneksi ke generativelanguage.googleapis.com langsung ──
# Windows sering menempatkan IPv6 di urutan teratas (timeout 15–20 detik).
# Monkey-patch getaddrinfo untuk mengutamakan AF_INET (IPv4).
_orig_getaddrinfo = socket.getaddrinfo

def _ipv4_first_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    results = _orig_getaddrinfo(host, port, family, type, proto, flags)
    ipv4 = [r for r in results if r[0] == socket.AF_INET]
    ipv6 = [r for r in results if r[0] != socket.AF_INET]
    return ipv4 + ipv6

socket.getaddrinfo = _ipv4_first_getaddrinfo

# Muat variabel dari file .env
load_dotenv()

# Tampilan untuk siswa memakai Streamlit (streamlit_app.py). Halaman Swagger (/docs, /redoc)
# dimatikan secara default; isi DEFI_TAMPILKAN_DOCS=1 di .env jika developer butuh untuk debugging.
_TAMPILKAN_DOCS = os.getenv("DEFI_TAMPILKAN_DOCS", "0").strip().lower() in ("1", "true", "ya", "yes")

app = FastAPI(
    title="PRISMA - Chatbot Defi Multimodal API",
    description="Otak Lokal TF-IDF (dataset.csv) + Kalkulator Dinamis + Gemini Vision untuk Siswa SD",
    version="2.1.0",
    docs_url="/docs" if _TAMPILKAN_DOCS else None,
    redoc_url="/redoc" if _TAMPILKAN_DOCS else None,
    openapi_url="/openapi.json" if _TAMPILKAN_DOCS else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATASET_PATH = os.path.join("data", "dataset.csv")
# Dataset tambahan pengetahuan umum SD (IPAS, Pancasila, Bahasa Inggris, dll). Opsional.
DATASET_TAMBAHAN = [os.path.join("data", "pengetahuan_umum.csv")]

# Urutan AI generatif untuk pertanyaan di luar dataset: "gemini,ollama" (pengetahuan lebih luas)
# atau "ollama,gemini" (offline-first, hemat kuota internet).
LLM_PRIORITAS = [p.strip().lower() for p in os.getenv("DEFI_LLM_PRIORITAS", "gemini,ollama").split(",") if p.strip()]
GEMINI_TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "").strip()

# Inisialisasi Gemini Client (aman meski API key belum diisi saat testing lokal)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if GEMINI_API_KEY:
    # Disable proxy/environment trust to avoid DNS lookup issues on Windows
    http_opts = types.HttpOptions(client_args={"trust_env": False}, async_client_args={"trust_env": False})
    gemini_client = genai.Client(api_key=GEMINI_API_KEY, http_options=http_opts)
else:
    gemini_client = None

# ── Konfigurasi Ollama (Mode Offline Lokal) ───────────────────────────────────
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL    = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")

# Prompt persona Defi untuk teks (Ollama & Gemini) — satu paragraf, ramah anak SD
DEFI_OLLAMA_SYSTEM = (
    "Kamu adalah Defi, kakak pendamping belajar yang ramah, sabar, dan ceria di platform PRISMA "
    "untuk siswa SD (Kelas 1-6, termasuk siswa berkebutuhan khusus). "
    "Jawab pertanyaan siswa dalam bahasa Indonesia yang sederhana, hangat, dan mudah dipahami anak SD. "
    "Pastikan fakta yang kamu sampaikan benar; jika tidak yakin, katakan jujur dan sarankan bertanya ke guru. "
    "Gunakan kalimat pendek (maksimal 10-12 kata), berikan langkah-langkah jika perlu menggunakan angka 1. 2. 3. "
    "dalam satu paragraf mengalir tanpa enter/newline. "
    "Selalu akhiri dengan satu kalimat penyemangat positif. "
    "Jangan gunakan tanda kutip ganda atau karakter newline di dalam jawabanmu. "
    + pedagogi.ATURAN_GUARDRAIL_LLM
)

# Pelacak tingkat bantuan scaffolding & penyimpanan sesi kuis (di memori server)
pelacak_bantuan = pedagogi.PelacakBantuan()
penyimpanan_kuis = pedagogi.PenyimpananKuis()

# Cache status Ollama agar tidak di-ping setiap request
_ollama_model_cache: Optional[str] = None
_ollama_cache_time: float = 0.0
_OLLAMA_CACHE_TTL = 60.0   # detik — cek ulang setiap 1 menit

# Instruksi karakter Defi saat membaca foto dari siswa
DEFI_VISION_SYSTEM_PROMPT = """
Kamu adalah Defi, kakak pendamping belajar yang ramah, sabar, dan ceria di platform PRISMA untuk siswa SD (termasuk siswa berkebutuhan khusus/ABK).
Tugasmu adalah membantu siswa memahami gambar atau foto yang mereka unggah (seperti foto soal matematika, teks bacaan, atau catatan pelajaran).

Jawablah dalam satu paragraf cerita pendek yang mengalir, gunakan urutan angka 1., 2., 3. untuk langkah‑langkah namun jangan memisahkan baris dengan enter. Semua kalimat harus terhubung secara natural, gunakan bahasa Indonesia yang hangat, sederhana, dan kalimat‑kalimat pendek (maksimal 10‑12 kata per kalimat).

Jika gambar tidak berhubungan dengan belajar (misalnya tangkapan layar game, foto artis, atau konten tidak pantas), ikuti BATASAN TOPIK di bawah.
""" + pedagogi.ATURAN_GUARDRAIL_LLM

# Daftar stop words Indonesia tanpa menghilangkan kata tanya/penjelas intent (apa, bagaimana, cara)
INDO_STOPWORDS = [
    "yang", "dan", "di", "ke", "dari", "adalah", "untuk",
    "dengan", "pada", "dalam", "sebuah", "suatu",
    "atau", "ini", "itu", "tersebut", "bisa", "dapat",
    "ya", "dong", "nih", "sih", "lah", "kah", "pun"
]

# Pemetaan morfologi kata berimbuhan umum materi SD ke kata dasar
STEM_MAP = {
    # Penjumlahan / Tambah
    "menjumlahkan": "jumlah",
    "penjumlahan": "jumlah",
    "menjumlah": "jumlah",
    "dijumlahkan": "jumlah",
    "dijumlah": "jumlah",
    "menambahkan": "tambah",
    "penambahan": "tambah",
    "ditambahkan": "tambah",
    "bertambah": "tambah",

    # Pengurangan / Kurang
    "mengurangkan": "kurang",
    "pengurangan": "kurang",
    "mengurang": "kurang",
    "dikurangkan": "kurang",
    "dikurang": "kurang",
    "berkurang": "kurang",

    # Perkalian / Kali
    "mengalikan": "kali",
    "perkalian": "kali",
    "dikalikan": "kali",
    "mengali": "kali",
    "dikali": "kali",
    "berkali": "kali",

    # Pembagian / Bagi
    "membagi": "bagi",
    "membagikan": "bagi",
    "pembagian": "bagi",
    "dibagikan": "bagi",
    "dibagi": "bagi",
    "terbagi": "bagi",

    # Menentukan / Tentu
    "menentukan": "tentu",
    "penentuan": "tentu",
    "ditentukan": "tentu",
    "tertentu": "tentu",

    # Menghitung / Hitung
    "menghitung": "hitung",
    "perhitungan": "hitung",
    "penghitungan": "hitung",
    "dihitung": "hitung",
    "berhitung": "hitung",

    # Membandingkan / Banding
    "membandingkan": "banding",
    "perbandingan": "banding",
    "dibandingkan": "banding",

    # Mengurutkan / Urut
    "mengurutkan": "urut",
    "pengurutan": "urut",
    "diurutkan": "urut",
    "berurutan": "urut",

    # Menyelesaikan / Selesai
    "menyelesaikan": "selesai",
    "penyelesaian": "selesai",
    "diselesaikan": "selesai",

    # Menemukan / Temu
    "menemukan": "temu",
    "penemuan": "temu",
    "ditemukan": "temu",

    # Mencari / Cari
    "mencari": "cari",
    "pencarian": "cari",
    "dicari": "cari",

    # Menyusun / Susun
    "menyusun": "susun",
    "penyusunan": "susun",
    "disusun": "susun",

    # Membedakan / Beda
    "membedakan": "beda",
    "perbedaan": "beda",
    "dibedakan": "beda",

    # Menjelaskan / Jelas
    "menjelaskan": "jelas",
    "penjelasan": "jelas",
    "dijelaskan": "jelas",

    # Mengukur / Ukur
    "mengukur": "ukur",
    "pengukuran": "ukur",
    "diukur": "ukur",

    # Membilang / Bilang
    "membilang": "bilang",
    "pembilangan": "bilang",
    "dibilang": "bilang",

    # Mengubah / Ubah
    "mengubah": "ubah",
    "perubahan": "ubah",
    "diubah": "ubah",

    # Menyederhanakan / Sederhana
    "menyederhanakan": "sederhana",
    "penyederhanaan": "sederhana",
    "disederhanakan": "sederhana",

    # Menggabungkan / Gabung
    "menggabungkan": "gabung",
    "penggabungan": "gabung",
    "digabungkan": "gabung",

    # Menulis / Tulis
    "menuliskan": "tulis",
    "menulis": "tulis",
    "penulisan": "tulis",
    "ditulis": "tulis",

    # Membaca / Baca
    "membaca": "baca",
    "bacaan": "baca",
    "pembacaan": "baca",
    "dibaca": "baca",

    # Menyimpulkan / Simpul
    "menyimpulkan": "simpul",
    "kesimpulan": "simpul",
    "penyimpulan": "simpul",
    "disimpulkan": "simpul",
}

# Kamus sinonim kata dasar materi SD
SYNONYMS = {
    "jumlah": ["tambah", "total", "gabung"],
    "tambah": ["jumlah", "total", "gabung"],
    "kurang": ["selisih"],
    "selisih": ["kurang"],
    "kali": ["lipat", "ganda"],
    "lipat": ["kali", "ganda"],
    "bagi": ["distribusi", "pecah"],
    "hitung": ["operasi", "kalkulasi"],
    "arti": ["definisi", "pengertian", "maksud", "makna"],
    "definisi": ["arti", "pengertian", "maksud", "makna"],
    "pengertian": ["arti", "definisi", "maksud", "makna"],
    "maksud": ["arti", "definisi", "pengertian", "makna"],
    "makna": ["arti", "definisi", "pengertian", "maksud"],
    "letak": ["posisi", "lokasi"],
    "posisi": ["letak", "lokasi"],
    "cara": ["langkah", "metode"],
    "langkah": ["cara", "metode"],
}


@lru_cache(maxsize=10000)
def stem_word(word: str) -> str:
    """Stemming kata menggunakan pemetaan morfologi dengan fallback Sastrawi dan cache cepat."""
    word = word.lower().strip()
    if word in STEM_MAP:
        return STEM_MAP[word]
    if _sastrawi_stemmer:
        s = _sastrawi_stemmer.stem(word)
        # Menjaga kata 'mengalikan' agar tidak keliru di-stem menjadi 'ali'
        if s == "ali" and "kali" in word:
            return "kali"
        return s
    return word


def preprocess_text(text: str) -> str:
    """Normalisasi teks, stemming morfologi, dan ekspansi sinonim kata dasar."""
    if not text:
        return ""
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", str(text).lower())
    tokens = cleaned.split()
    processed_tokens = []
    for tok in tokens:
        if tok in INDO_STOPWORDS:
            continue
        stemmed = stem_word(tok)
        processed_tokens.append(stemmed)
        if stemmed in SYNONYMS:
            processed_tokens.extend(SYNONYMS[stemmed])
    return " ".join(processed_tokens)


# ============================================================================
# MODUL KALKULATOR PENJELASAN LANGKAH-DEMI-LANGKAH (OPERASI HITUNG DINAMIS)
# ============================================================================

def clean_param(val: Optional[str]) -> Optional[str]:
    """Bersihkan nilai parameter string kosong atau nilai default Swagger UI ('string')."""
    if val is None:
        return None
    val_clean = str(val).strip()
    if not val_clean or val_clean.lower() == "string":
        return None
    return val_clean


EXCLUDE_WORDS = {
    # Simbol operator huruf — WAJIB ada agar "x", "X", "*" tidak jadi satuan
    "x", "X", "×", "*",

    # Operator matematika & kata kerja hitung
    "tambah", "ditambah", "menambahkan", "penambahan", "plus",
    "kurang", "dikurang", "mengurangkan", "pengurangan", "minus", "selisih",
    "kali", "dikali", "mengalikan", "perkalian", "kalikan", "silang",
    "bagi", "dibagi", "membagi", "pembagian", "bagikan",
    "hitung", "menghitung", "hitunglah", "selesaikan", "menyelesaikan",

    # Kata penghubung & preposisi
    "dan", "dengan", "sama", "oleh", "kepada", "ke", "di", "dari", "pada", "untuk",
    "antara", "atau", "seperti", "yaitu",

    # Kata tanya & partikel
    "berapa", "apakah", "apa", "bagaimana", "gimana", "kapan", "dimana",
    "siapa", "mengapa", "kenapa",
    "ya", "dong", "sih", "nih", "kah", "lah", "pun", "deh", "kan",

    # Kata penunjuk & umum
    "ini", "itu", "tersebut", "hasil", "hasilnya", "jumlah", "total",
    "menjadi", "jadi", "adalah", "ada"
}


def extract_benda(query: str) -> Optional[str]:
    """Ekstraksi nama benda/satuan setelah angka dari pertanyaan siswa.
    Mengabaikan semua kata operator/penghubung di EXCLUDE_WORDS (termasuk 'x', 'X', '*').
    """
    matches = re.findall(r"\d+(?:[.,]\d+)?\s+(?:buah\s+|ekor\s+|lembar\s+)?([a-zA-Z]+)", query.lower())
    for word in matches:
        if word not in EXCLUDE_WORDS and len(word) > 1:
            return word
    return None


def is_int(val: float) -> bool:
    return val == int(val)


def format_num(val: float) -> str:
    """Format angka ramah anak SD dengan koma untuk desimal."""
    if is_int(val):
        return str(int(val))
    return f"{val:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def explain_addition(a: float, b: float, benda: Optional[str] = None) -> str:
    res = a + b
    sa, sb, sr = format_num(a), format_num(b), format_num(res)
    nama_benda = benda if benda else "buah apel"
    satuan_label = f" {benda}" if benda else ""

    # Angka kecil (keduanya <= 10): Gunakan ilustrasi benda konkret dan hitung maju
    if is_int(a) and is_int(b) and 0 <= a <= 10 and 0 <= b <= 10:
        ia, ib, ir = int(a), int(b), int(res)
        return (
            f"Halo! Yuk, kita selesaikan penjumlahan {ia} + {ib}{satuan_label} bersama Defi dengan langkah mudah:\n\n"
            f"1. Bayangkan kamu memiliki {ia} {nama_benda}.\n"
            f"2. Lalu kamu menambahkan lagi {ib} {nama_benda}.\n"
            f"3. Sekarang kita hitung maju sebanyak {ib} langkah dari {ia}: hasilnya adalah {ir} {nama_benda}.\n\n"
            f"Kesimpulan:\n"
            f"Jadi, hasil dari {ia} + {ib}{satuan_label} adalah {ir}{satuan_label}.\n\n"
            f"Pintar sekali! Belajar berhitung bersama Defi itu seru dan mudah. Semangat terus ya!"
        )

    # Angka puluhan / ratusan (> 10): Wajib jelaskan menggunakan cara bersusun / nilai tempat
    if is_int(a) and is_int(b):
        ia, ib, ir = int(a), int(b), int(res)
        satuan_a, satuan_b = ia % 10, ib % 10
        puluhan_a, puluhan_b = (ia // 10) % 10, (ib // 10) % 10

        sum_satuan = satuan_a + satuan_b
        sum_puluhan = puluhan_a + puluhan_b

        steps = [
            f"1. Uraikan bilangan berdasarkan nilai tempatnya:\n"
            f"   - {ia} = {ia - satuan_a} ({puluhan_a} puluhan) + {satuan_a} satuan.\n"
            f"   - {ib} = {ib - satuan_b} ({puluhan_b} puluhan) + {satuan_b} satuan.",
            f"2. Jumlahkan angka satuan terlebih dahulu:\n"
            f"   - {satuan_a} satuan + {satuan_b} satuan = {sum_satuan} satuan."
        ]

        if sum_satuan >= 10:
            simpan = sum_satuan // 10
            sisa_satuan = sum_satuan % 10
            steps.append(
                f"3. Karena hasil satuan adalah {sum_satuan} (lebih dari 9), simpan {simpan} ke nilai puluhan dan tulis satuannya {sisa_satuan}.\n"
                f"4. Jumlahkan angka puluhan beserta angka simpanan:\n"
                f"   - {puluhan_a} puluhan + {puluhan_b} puluhan + {simpan} simpanan = {sum_puluhan + simpan} puluhan.\n"
                f"5. Gabungkan hasil puluhan dan satuan untuk mendapatkan jawaban akhir: {ir}{satuan_label}."
            )
        else:
            steps.append(
                f"3. Jumlahkan angka puluhannya:\n"
                f"   - {puluhan_a} puluhan + {puluhan_b} puluhan = {sum_puluhan} puluhan (nilainya {sum_puluhan * 10}).\n"
                f"4. Gabungkan hasil puluhan dan satuannya: {sum_puluhan * 10} + {sum_satuan} = {ir}{satuan_label}."
            )

        step_text = "\n\n".join(steps)
        return (
            f"Halo! Yuk, kita selesaikan penjumlahan {ia} + {ib}{satuan_label} dengan cara bersusun dan nilai tempat bersama Defi:\n\n"
            f"{step_text}\n\n"
            f"Kesimpulan:\n"
            f"Jadi, {ia}{satuan_label} + {ib}{satuan_label} = {ir}{satuan_label}.\n\n"
            f"Hebat sekali! Kamu sudah menyelesaikan penjumlahan langkah demi langkah dengan sangat teliti. Tetap semangat belajar ya!"
        )

    return (
        f"Halo! Yuk, kita hitung penjumlahan {sa} + {sb}{satuan_label} bersama Defi:\n\n"
        f"1. Sejajarkan tanda koma desimal atau nilai tempat kedua bilangan.\n"
        f"2. Jumlahkan angka dari bagian paling kanan hingga paling kiri.\n"
        f"3. Hasil penjumlahan yang diperoleh adalah {sr}{satuan_label}.\n\n"
        f"Kesimpulan:\n"
        f"Jadi, {sa}{satuan_label} + {sb}{satuan_label} = {sr}{satuan_label}.\n\n"
        f"Luar biasa! Kamu sangat teliti dalam berhitung. Tetap semangat ya!"
    )


def explain_subtraction(a: float, b: float, benda: Optional[str] = None) -> str:
    res = a - b
    sa, sb, sr = format_num(a), format_num(b), format_num(res)
    nama_benda = benda if benda else "kelereng"
    satuan_label = f" {benda}" if benda else ""

    # Angka kecil (keduanya <= 10): Gunakan ilustrasi benda konkret dan hitung mundur
    if is_int(a) and is_int(b) and 0 <= a <= 10 and 0 <= b <= 10 and a >= b:
        ia, ib, ir = int(a), int(b), int(res)
        return (
            f"Halo! Yuk, kita selesaikan pengurangan {ia} - {ib}{satuan_label} bersama Defi dengan langkah mudah:\n\n"
            f"1. Bayangkan kamu memiliki {ia} {nama_benda}.\n"
            f"2. Lalu sebanyak {ib} {nama_benda} diambil atau diberikan kepada temanmu.\n"
            f"3. Sekarang kita hitung mundur sebanyak {ib} langkah dari {ia}: hasilnya tersisa {ir} {nama_benda}.\n\n"
            f"Kesimpulan:\n"
            f"Jadi, {ia}{satuan_label} - {ib}{satuan_label} = {ir}{satuan_label}.\n\n"
            f"Pintar sekali! Pengurangan dengan benda nyata membuat berhitung jadi sangat mudah. Semangat terus ya!"
        )

    # Angka puluhan / ratusan (> 10): Wajib jelaskan menggunakan cara bersusun / nilai tempat
    if is_int(a) and is_int(b):
        ia, ib, ir = int(a), int(b), int(res)
        satuan_a, satuan_b = ia % 10, ib % 10
        puluhan_a, puluhan_b = (ia // 10) % 10, (ib // 10) % 10

        steps = [
            f"1. Uraikan bilangan berdasarkan nilai tempatnya:\n"
            f"   - {ia} = {puluhan_a} puluhan + {satuan_a} satuan.\n"
            f"   - {ib} = {puluhan_b} puluhan + {satuan_b} satuan."
        ]

        if satuan_a >= satuan_b:
            steps.append(
                f"2. Kurangkan angka satuannya:\n"
                f"   - {satuan_a} satuan - {satuan_b} satuan = {satuan_a - satuan_b} satuan."
            )
            steps.append(
                f"3. Kurangkan angka puluhannya:\n"
                f"   - {puluhan_a} puluhan - {puluhan_b} puluhan = {puluhan_a - puluhan_b} puluhan (nilainya {(puluhan_a - puluhan_b) * 10})."
            )
            steps.append(
                f"4. Gabungkan hasil puluhan dan satuannya: {(puluhan_a - puluhan_b) * 10} + {satuan_a - satuan_b} = {ir}{satuan_label}."
            )
        else:
            steps.append(
                f"2. Karena satuan {satuan_a} lebih kecil dari {satuan_b}, pinjam 1 puluhan (10) dari angka depan:\n"
                f"   - Satuan menjadi: {satuan_a} + 10 = {satuan_a + 10}.\n"
                f"   - Puluhan tersisa: {puluhan_a} - 1 = {puluhan_a - 1} puluhan."
            )
            steps.append(
                f"3. Kurangkan angka satuannya:\n"
                f"   - {satuan_a + 10} satuan - {satuan_b} satuan = {satuan_a + 10 - satuan_b} satuan."
            )
            steps.append(
                f"4. Kurangkan angka puluhannya:\n"
                f"   - {puluhan_a - 1} puluhan - {puluhan_b} puluhan = {puluhan_a - 1 - puluhan_b} puluhan."
            )
            steps.append(
                f"5. Gabungkan hasil akhir sehingga diperoleh: {ir}{satuan_label}."
            )

        step_text = "\n\n".join(steps)
        return (
            f"Halo! Yuk, kita selesaikan pengurangan {ia} - {ib}{satuan_label} bersama Defi:\n\n"
            f"{step_text}\n\n"
            f"Kesimpulan:\n"
            f"Jadi, {ia}{satuan_label} - {ib}{satuan_label} = {ir}{satuan_label}.\n\n"
            f"Hebat sekali! Pengurangan dengan cara bersusun membuat hitunganmu rapi dan tepat. Semangat terus belajarnya ya!"
        )

    return (
        f"Halo! Yuk, kita hitung pengurangan {sa} - {sb}{satuan_label} bersama Defi:\n\n"
        f"1. Kurangkan kedua bilangan secara bertahap.\n"
        f"2. Hasil pengurangan yang didapat adalah {sr}{satuan_label}.\n\n"
        f"Kesimpulan:\n"
        f"Jadi, {sa}{satuan_label} - {sb}{satuan_label} = {sr}{satuan_label}.\n\n"
        f"Luar biasa! Teruslah rajin berlatih berhitung ya!"
    )


def explain_multiplication(a: float, b: float, benda: Optional[str] = None) -> str:
    res = a * b
    sa, sb, sr = format_num(a), format_num(b), format_num(res)
    satuan_label = f" {benda}" if benda else ""
    nama_benda = benda if benda else "benda"

    if is_int(a) and is_int(b) and a >= 0 and b >= 0:
        ia, ib, ir = int(a), int(b), int(res)

        if ia <= 10:
            add_terms = " + ".join([f"{ib}{satuan_label}"] * ia) if ia > 0 else "0"
            add_alt = " + ".join([f"{ia}{satuan_label}"] * ib) if ib > 0 and ib <= 10 else ""
        else:
            add_terms = " + ".join([f"{ia}{satuan_label}"] * ib) if ib > 0 and ib <= 10 else f"{ia} x {ib}"
            add_alt = ""

        if ia <= 10 and ib <= 10:
            alt_line = f"3. Kamu juga bisa memikirkannya sebagai {ib} kelompok berisi {ia} {nama_benda}: {add_alt} = {ir}{satuan_label}.\n\n" if add_alt else ""
            return (
                f"Halo! Yuk, kita selesaikan perkalian {ia} x {ib}{satuan_label} bersama Defi!\n\n"
                f"Konsep dasar perkalian adalah penjumlahan berulang:\n"
                f"{ia} x {ib} artinya angka {ib}{satuan_label} dijumlahkan sebanyak {ia} kali ({add_terms}).\n\n"
                f"Langkah-langkah pengerjaannya:\n"
                f"1. Tulis bentuk penjumlahan berulang: {add_terms}\n"
                f"2. Hitung hasil penjumlahan berulang tersebut: {add_terms} = {ir}{satuan_label}\n"
                f"{alt_line}"
                f"Kesimpulan:\n"
                f"Jadi, hasil dari {ia} x {ib}{satuan_label} adalah {ir}{satuan_label}.\n\n"
                f"Keren banget! Kamu sudah paham konsep perkalian dengan sangat baik. Tetap semangat belajar ya!"
            )
        else:
            bawah, atas = min(ia, ib), max(ia, ib)
            satuan_atas = atas % 10
            puluhan_atas = (atas // 10) % 10

            k1 = bawah * satuan_atas
            tulis_k1 = k1 % 10
            simpan_k1 = k1 // 10

            return (
                f"Halo! Yuk, kita selesaikan perkalian {ia} x {ib}{satuan_label} bersama Defi!\n\n"
                f"Konsep dasar perkalian adalah penjumlahan berulang:\n"
                f"{ia} x {ib} artinya menjumlahkan {atas}{satuan_label} sebanyak {bawah} kali.\n\n"
                f"Kita bisa menyelesaikannya dengan cara perkalian bersusun:\n"
                f"1. Kalikan pengali ({bawah}) dengan satuan ({satuan_atas}):\n"
                f"   {bawah} x {satuan_atas} = {k1}. Tulis angka {tulis_k1} di tempat satuan, dan simpan {simpan_k1}.\n"
                f"2. Kalikan pengali ({bawah}) dengan puluhan ({puluhan_atas}):\n"
                f"   {bawah} x {puluhan_atas} = {bawah * puluhan_atas}. Tambahkan simpanan ({simpan_k1}): {bawah * puluhan_atas} + {simpan_k1} = {bawah * puluhan_atas + simpan_k1}.\n"
                f"3. Gabungkan seluruh angka sehingga diperoleh hasil akhir {ir}{satuan_label}.\n\n"
                f"Kesimpulan:\n"
                f"Jadi, hasil dari {ia} x {ib}{satuan_label} adalah {ir}{satuan_label}.\n\n"
                f"Luar biasa! Kamu hebat bisa mengikuti perkalian langkah demi langkah dengan teliti. Semangat terus belajarnya ya!"
            )

    return (
        f"Halo! Yuk, kita hitung perkalian {sa} x {sb}{satuan_label} bersama Defi:\n\n"
        f"1. Kalikan kedua bilangan dengan teliti.\n"
        f"2. Hasil akhir yang didapat adalah {sr}{satuan_label}.\n\n"
        f"Kesimpulan:\n"
        f"Jadi, {sa} x {sb}{satuan_label} = {sr}{satuan_label}.\n\n"
        f"Hebat sekali! Teruslah rajin berlatih berhitung ya!"
    )


def explain_division(a: float, b: float, benda: Optional[str] = None) -> str:
    if b == 0:
        return (
            "Wah, dalam matematika kita tidak bisa membagi sebuah bilangan dengan angka 0 ya! "
            "Coba ganti angka pembaginya dengan angka lain selain 0 ya, semangat!"
        )

    res = a / b
    sa, sb, sr = format_num(a), format_num(b), format_num(res)
    satuan_label = f" {benda}" if benda else ""
    nama_benda = benda if benda else "buah kue"

    if is_int(a) and is_int(b) and a >= 0 and b > 0:
        ia, ib = int(a), int(b)
        quotient = ia // ib
        remainder = ia % ib

        if remainder == 0:
            return (
                f"Halo! Yuk, kita selesaikan pembagian {ia} : {ib}{satuan_label} bersama Defi!\n\n"
                f"Konsep pembagian adalah membagi sama rata (adil) tanpa ada sisa.\n"
                f"Bayangkan kamu punya {ia} {nama_benda} yang ingin dibagikan secara adil kepada {ib} teman.\n\n"
                f"Langkah-langkah pengerjaannya:\n"
                f"1. Kita bagi {ia} {nama_benda} ke dalam {ib} kelompok secara sama rata.\n"
                f"2. Setiap kelompok mendapatkan tepat {quotient} {nama_benda}.\n"
                f"3. Karena {ib} x {quotient} = {ia}, maka semua {nama_benda} terbagi habis tanpa sisa (sisa 0).\n\n"
                f"Kesimpulan:\n"
                f"Jadi, hasil dari {ia} : {ib}{satuan_label} adalah {quotient}{satuan_label}.\n\n"
                f"Pintar sekali! Langkah-langkahmu sangat tepat dan rapi. Tetap semangat belajar ya!"
            )
        else:
            desimal_str = format_num(res)
            return (
                f"Halo! Yuk, kita selesaikan pembagian {ia} : {ib} bersama Defi!\n\n"
                f"Konsep pembagian adalah membagi secara adil (sama rata) kepada beberapa orang/kelompok.\n"
                f"Bayangkan kamu punya {ia} {nama_benda} yang ingin dibagikan adil kepada {ib} temanmu.\n\n"
                f"Langkah-langkah pengerjaannya:\n"
                f"1. Setiap teman mendapatkan {quotient} {nama_benda} secara utuh.\n"
                f"   {nama_benda.capitalize()} yang sudah terbagikan adalah {ib} x {quotient} = {ib * quotient} {nama_benda}.\n"
                f"2. Hitung sisa {nama_benda} yang belum terbagikan:\n"
                f"   {ia} - {ib * quotient} = {remainder} {nama_benda} tersisa (karena {remainder} kurang dari {ib}, tidak bisa dibagikan utuh).\n"
                f"3. Bentuk pembagian bersisa:\n"
                f"   {ia} : {ib} = {quotient} sisa {remainder}{satuan_label}.\n"
                f"4. Bentuk bilangan desimal (koma):\n"
                f"   Sisa {remainder} dibagi {ib} menghasilkan {format_num(remainder / ib)}.\n"
                f"   Jika digabungkan dengan hasil bulat {quotient}, menjadi {desimal_str}{satuan_label}.\n\n"
                f"Kesimpulan:\n"
                f"Jadi, {ia} dibagi {ib} hasilnya adalah {quotient} sisa {remainder}{satuan_label} (atau dalam bentuk desimal = {desimal_str}{satuan_label}).\n\n"
                f"Hebat sekali! Kamu sudah mengerti pembagian bersisa dan bentuk desimal dengan sangat baik. Tetap semangat ya!"
            )

    return (
        f"Halo! Yuk, kita hitung pembagian {sa} : {sb}{satuan_label} bersama Defi:\n\n"
        f"1. Bagi bilangan {sa} dengan {sb} secara bertahap.\n"
        f"2. Hasil pembagian yang diperoleh adalah {sr}{satuan_label}.\n\n"
        f"Kesimpulan:\n"
        f"Jadi, {sa} : {sb}{satuan_label} = {sr}{satuan_label}.\n\n"
        f"Pintar sekali! Belajar matematika bersama Defi selalu menyenangkan, kan?"
    )


def parse_raw_number(s: str) -> float:
    return float(s.replace(",", "."))


def solve_dynamic_math(query: str, kelas: Optional[str] = None):
    """
    Parser matematika dinamis yang mengekstrak ekspresi aritmatika dari kalimat
    maupun simbol sebelum TF-IDF dijalankan tanpa memotong digit puluhan/ratusan.
    """
    if not query:
        return None

    kelas = clean_param(kelas)
    raw = query.lower().strip()
    raw = re.sub(r"[?!]+$", "", raw).strip()

    # 1. Ekstraksi seluruh angka utuh menggunakan re.findall agar digit tidak terpotong
    numbers = re.findall(r"\d+(?:[.,]\d+)?", raw)
    if len(numbers) < 2:
        return None

    n1_str, n2_str = numbers[0], numbers[1]

    # 2. Deteksi operator aritmatika
    op_key = None
    if re.search(r"(\d+\s*[:/÷]\s*\d+|\b(?:bagi|dibagi|membagi|bagikan|pembagian)\b)", raw):
        op_key = "div"
    elif re.search(r"(\*|×|\d+\s*[xX]\s*\d+|\b(?:kali|dikali|mengalikan|kalikan|perkalian)\b)", raw):
        op_key = "mul"
    elif re.search(r"(\d+\s*-\s*\d+|\b(?:kurang|dikurang|mengurangkan|kurangkan|pengurangan|selisih)\b)", raw):
        op_key = "sub"
    elif re.search(r"(\+|\b(?:tambah|ditambah|menjumlahkan|jumlahkan|dijumlahkan|penjumlahan|jumlah|gabung|gabungkan)\b)", raw):
        op_key = "add"

    if not op_key:
        return None

    try:
        a = parse_raw_number(n1_str)
        b = parse_raw_number(n2_str)
    except ValueError:
        return None

    # 3. Deteksi nama benda/satuan setelah angka
    benda = extract_benda(query)
    satuan_suffix = f" {benda}" if benda else ""

    if op_key == "add":
        jawaban = explain_addition(a, b, benda=benda)
        op_label = "Penjumlahan"
    elif op_key == "sub":
        jawaban = explain_subtraction(a, b, benda=benda)
        op_label = "Pengurangan"
    elif op_key == "mul":
        jawaban = explain_multiplication(a, b, benda=benda)
        op_label = "Perkalian"
    elif op_key == "div":
        jawaban = explain_division(a, b, benda=benda)
        op_label = "Pembagian"
    else:
        return None

    return {
        "sumber": "kalkulator_matematika",
        "status": "success",
        "confidence": 1.0,
        "jawaban": re.sub(r'\s+', ' ', jawaban).strip().replace('"', "'"),
        "metadata": {
            "id_data": "MATH_DYNAMIC",
            "operasi": op_key,
            "bilangan": [a, b],
            "kelas": kelas or "Semua Kelas",
            "kategori": "numerasi",
            "topik": f"{op_label} ({format_num(a)}{satuan_suffix} dan {format_num(b)}{satuan_suffix})",
            "capaian_pembelajaran": f"Menghitung {op_label.lower()} matematika dinamis langkah demi langkah",
        },
    }


# ============================================================================
# PEMROSESAN GAMBAR & VISION HELPER
# ============================================================================

def compress_and_resize_image(image_bytes: bytes, max_dim: int = 1024, quality: int = 80) -> bytes:
    """
    Kompresi dan resize gambar otomatis menggunakan Pillow sebelum dikirim ke Gemini:
    - Dimensi maksimal sisi terpanjang diubah menjadi 1024px (pertahankan rasio aspek)
    - Konversi ke format JPEG dengan kualitas 80% untuk meminimalkan payload
    """
    img = Image.open(io.BytesIO(image_bytes))

    # Konversi channel transparansi atau mode palet ke RGB
    if img.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        background.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
        img = background
    elif img.mode != "RGB":
        img = img.convert("RGB")

    w, h = img.size
    if max(w, h) > max_dim:
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

    output_io = io.BytesIO()
    img.save(output_io, format="JPEG", quality=quality, optimize=True)
    return output_io.getvalue()


# ============================================================================
# OTAK LOKAL TF-IDF DATASET
# ============================================================================

class ChatTextRequest(BaseModel):
    pertanyaan: str
    kelas: Optional[str] = None      # Contoh: "Kelas 3" (opsional)
    kategori: Optional[str] = None   # Contoh: "literasi", "numerasi", "gabungan" (opsional)
    # "belajar" (default, otomatis scaffolding jika terdeteksi soal kuis),
    # "kuis" (selalu tahan jawaban), "belajar_langsung" (selalu jawab langsung, mis. untuk guru)
    mode: Optional[str] = None
    tingkat_bantuan: Optional[int] = Field(None, ge=1, le=3)  # 1 petunjuk ringan … 3 pembahasan penuh
    id_sesi: Optional[str] = None    # ID sesi siswa agar tingkat petunjuk naik otomatis


def _baca_csv(path: str) -> pd.DataFrame:
    for enc in ["utf-8-sig", "utf-8", "cp1252", "latin1"]:
        try:
            return pd.read_csv(path, encoding=enc, sep=";")
        except Exception:
            continue
    # Fallback jika separator bukan ';'
    for enc in ["utf-8-sig", "utf-8", "cp1252", "latin1"]:
        try:
            return pd.read_csv(path, encoding=enc, sep=None, engine="python")
        except Exception:
            continue
    raise ValueError(f"Gagal membaca file CSV {path}. Pastikan format file valid.")


class DefiLocalEngine:
    def __init__(self, csv_path: str, extra_paths: Optional[list[str]] = None):
        self.csv_path = csv_path
        self.extra_paths = extra_paths or []
        self.df = pd.DataFrame()
        self.vectorizer = None
        self.tfidf_matrix = None
        self.load_dataset()

    def load_dataset(self):
        if not os.path.exists(self.csv_path):
            raise FileNotFoundError(f"File dataset tidak ditemukan di: {self.csv_path}")

        frames = [_baca_csv(self.csv_path)]
        for extra in self.extra_paths:
            if os.path.exists(extra):
                try:
                    frames.append(_baca_csv(extra))
                    print(f"[DefiEngine] Dataset tambahan dimuat: {extra}")
                except Exception as e:
                    print(f"[DefiEngine] Lewati dataset tambahan {extra}: {e}")
        loaded_df = pd.concat(frames, ignore_index=True)

        loaded_df["kelas"] = loaded_df["kelas"].astype(str).str.strip()
        loaded_df["kategori"] = loaded_df["kategori"].astype(str).str.strip().str.lower()

        # Pembobotan kolom untuk pencarian TF-IDF
        loaded_df["search_corpus"] = (
            (loaded_df["pertanyaan_atau_topik"].fillna("") + " ") * 3
            + (loaded_df["kata_kunci"].fillna("") + " ") * 2
            + loaded_df["capaian_pembelajaran"].fillna("")
        )

        # Preprocessing & stemming morfologi Indonesia pada seluruh korpus
        loaded_df["search_processed"] = loaded_df["search_corpus"].apply(preprocess_text)

        self.df = loaded_df
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2))
        self.tfidf_matrix = self.vectorizer.fit_transform(self.df["search_processed"])
        print(f"[DefiEngine] Berhasil memuat {len(self.df)} baris materi")

    def cari_banyak(self, query: str, kelas: Optional[str] = None, top_k: int = 5, threshold: float = 0.1) -> list[dict]:
        """Ambil beberapa baris materi paling relevan (dipakai bank soal offline & petunjuk konsep)."""
        subset = self.df[self.df["kategori"] != "kuis"]  # soal kuis asli tidak dijadikan bank soal
        kelas = clean_param(kelas)
        if kelas:
            sub = subset[subset["kelas"].str.lower() == kelas.strip().lower()]
            if not sub.empty:
                subset = sub
        query_vec = self.vectorizer.transform([preprocess_text(query)])
        sims = cosine_similarity(query_vec, self.tfidf_matrix[subset.index]).flatten()
        urut = sims.argsort()[::-1][:top_k]
        return [self.df.loc[subset.index[i]].to_dict() for i in urut if sims[i] >= threshold]

    def search(self, query: str, kelas: Optional[str] = None, kategori: Optional[str] = None, threshold: float = 0.25):
        # 1. Bersihkan parameter input default Swagger UI ('string' / '')
        kelas = clean_param(kelas)
        kategori = clean_param(kategori)

        # 2. Periksa apakah pertanyaan adalah operasi matematika dinamis
        math_result = solve_dynamic_math(query, kelas=kelas)
        if math_result:
            return math_result

        # 3. Lakukan pencarian TF-IDF pada dataset lokal
        return self.search_tfidf(query=query, kelas=kelas, kategori=kategori, threshold=threshold)

    def search_tfidf(self, query: str, kelas: Optional[str] = None, kategori: Optional[str] = None, threshold: float = 0.25):
        """Pencarian TF-IDF murni dari dataset CSV (tanpa kalkulator & tanpa Ollama)."""
        subset = self.df.copy()

        if kelas:
            subset = subset[subset["kelas"].str.lower() == kelas.strip().lower()]
        if kategori:
            kat = kategori.strip().lower()
            subset = subset[subset["kategori"].str.lower().isin([kat, "gabungan"])]

        if subset.empty:
            subset = self.df

        sub_indices = subset.index
        processed_query = preprocess_text(query)
        query_vec = self.vectorizer.transform([processed_query])
        similarities = cosine_similarity(query_vec, self.tfidf_matrix[sub_indices]).flatten()

        best_pos = similarities.argmax()
        best_score = float(similarities[best_pos])

        if best_score < threshold:
            return {
                "sumber": "lokal_csv",
                "status": "not_found",
                "confidence": round(best_score, 3),
                "jawaban": (
                    "Maaf ya, Defi belum menemukan materi yang pas untuk pertanyaan itu. "
                    "Coba tanyakan topik pelajaran SD dengan kata yang lebih jelas, atau unggah foto soalnya ke Defi ya!"
                ),
                "metadata": None,
            }

        matched_row = self.df.loc[sub_indices[best_pos]]
        return {
            "sumber": "lokal_csv",
            "status": "success",
            "confidence": round(best_score, 3),
            "jawaban": matched_row["jawaban"],
            "metadata": {
                "id_data": matched_row["id_data"],
                "kelas": matched_row["kelas"],
                "kategori": matched_row["kategori"],
                "topik": matched_row["pertanyaan_atau_topik"],
                "capaian_pembelajaran": matched_row["capaian_pembelajaran"],
            },
        }


# Inisialisasi mesin pencarian lokal dari data/dataset.csv
defi_local = DefiLocalEngine(DATASET_PATH, DATASET_TAMBAHAN)

# Penjelas langkah-demi-langkah dipakai sebagai pembahasan bank soal matematika
PENJELAS_MATEMATIKA = {
    "add": explain_addition,
    "sub": explain_subtraction,
    "mul": explain_multiplication,
    "div": explain_division,
}


# ============================================================================
# OLLAMA OFFLINE HELPER FUNCTIONS
# ============================================================================

def _clean_jawaban(text: str) -> str:
    """Normalisasi semua jawaban: satu paragraf, tanpa \\n, tanpa kutip ganda."""
    return re.sub(r'\s+', ' ', text or "").strip().replace('"', "'")


async def _get_ollama_model() -> Optional[str]:
    """Cek model Ollama yang tersedia. Pakai cache 60 detik agar tidak spam ping."""
    global _ollama_model_cache, _ollama_cache_time
    now = time.monotonic()
    if _ollama_model_cache is not None and (now - _ollama_cache_time) < _OLLAMA_CACHE_TTL:
        return _ollama_model_cache

    preferred_order = [
        OLLAMA_MODEL,
        "qwen2.5:1.5b", "qwen2.5:3b", "gemma2:2b", "llama3.2:1b", "phi3:mini",
    ]
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            if resp.status_code == 200:
                models = [m["name"] for m in resp.json().get("models", [])]
                # Pilih sesuai urutan prioritas
                for pref in preferred_order:
                    for m in models:
                        if m.startswith(pref.split(":")[0]):
                            _ollama_model_cache = m
                            _ollama_cache_time = now
                            return m
                # Fallback: ambil model pertama yang tersedia
                if models:
                    _ollama_model_cache = models[0]
                    _ollama_cache_time = now
                    return models[0]
    except Exception:
        pass

    _ollama_model_cache = None
    _ollama_cache_time = now
    return None


async def _get_ollama_vision_model() -> Optional[str]:
    """Cek model vision Ollama (moondream, llava) untuk offline /chat-foto."""
    vision_keywords = ["moondream", "llava", "bakllava", "minicpm-v", "llava-phi"]
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            if resp.status_code == 200:
                models = [m["name"] for m in resp.json().get("models", [])]
                for m in models:
                    if any(kw in m.lower() for kw in vision_keywords):
                        return m
    except Exception:
        pass
    return None


async def _ask_ollama(
    pertanyaan: str, model: str, kelas: Optional[str] = None,
    system: Optional[str] = None, json_mode: bool = False, num_predict: int = 250,
) -> Optional[str]:
    """Panggil Ollama API /api/generate secara async. Return None jika gagal."""
    konteks = f"Siswa {kelas}. " if kelas else ""
    prompt = f"{konteks}Pertanyaan: {pertanyaan}"
    payload = {
        "model": model,
        "system": system or DEFI_OLLAMA_SYSTEM,
        "prompt": prompt,
        "stream": False,
        "options": {"num_predict": num_predict, "temperature": 0.4},
    }
    if json_mode:
        payload["format"] = "json"
    try:
        async with httpx.AsyncClient(timeout=60.0 if json_mode else 30.0) as client:
            resp = await client.post(f"{OLLAMA_BASE_URL}/api/generate", json=payload)
            if resp.status_code == 200:
                raw = resp.json().get("response", "").strip()
                if not raw:
                    return None
                return raw if json_mode else _clean_jawaban(raw)
    except Exception:
        pass
    return None


# ============================================================================
# GEMINI TEKS (PENGETAHUAN UMUM LEBIH LUAS & BANK SOAL)
# ============================================================================

_gemini_text_models_cache: Optional[list[str]] = None
_gemini_tanpa_thinking: set[str] = set()   # model yang menolak thinking_config (mis. flash-lite)
# Model teks default: flash-lite cepat (± 3 detik), lalu flash sebagai cadangan
DEFAULT_TEXT_MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]


def _gemini_text_models() -> list[str]:
    """Daftar model Gemini untuk teks (di-cache agar models.list() tidak dipanggil tiap request)."""
    global _gemini_text_models_cache
    if _gemini_text_models_cache is None:
        utama = ([GEMINI_TEXT_MODEL] if GEMINI_TEXT_MODEL else []) + DEFAULT_TEXT_MODELS
        models = []
        for m in utama + get_candidate_vision_models():
            if m not in models:
                models.append(m)
        _gemini_text_models_cache = models[:4]
    return _gemini_text_models_cache


def _gemini_config(system: str, json_mode: bool, max_tokens: int, pakai_thinking: bool):
    config_args = {"system_instruction": system, "temperature": 0.4, "max_output_tokens": max_tokens}
    if json_mode:
        config_args["response_mime_type"] = "application/json"
    if pakai_thinking and hasattr(types, "ThinkingConfig"):
        try:
            config_args["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        except Exception:
            pass
    try:
        return types.GenerateContentConfig(**config_args)
    except Exception:
        config_args.pop("thinking_config", None)
        return types.GenerateContentConfig(**config_args)


async def _ask_gemini_text(
    prompt: str, system: str, json_mode: bool = False, max_tokens: int = 450, timeout: float = 25.0,
) -> Optional[str]:
    """Panggil Gemini untuk teks. Return None jika API key kosong, offline, atau semua model gagal."""
    global _gemini_text_models_cache
    if gemini_client is None:
        return None

    for model_name in list(_gemini_text_models()):
        pakai_thinking = model_name not in _gemini_tanpa_thinking
        for _ in range(2):  # percobaan kedua hanya jika thinking_config ditolak
            try:
                response = await asyncio.wait_for(
                    gemini_client.aio.models.generate_content(
                        model=model_name, contents=prompt,
                        config=_gemini_config(system, json_mode, max_tokens, pakai_thinking),
                    ),
                    timeout=timeout,
                )
                if response and response.text:
                    return response.text.strip() if json_mode else _clean_jawaban(response.text)
                break
            except (asyncio.TimeoutError, TimeoutError):
                break
            except Exception as e:
                if is_connection_error(e):
                    return None  # offline: jangan coba model lain
                pesan = str(e)
                if pakai_thinking and "INVALID_ARGUMENT" in pesan:
                    _gemini_tanpa_thinking.add(model_name)
                    pakai_thinking = False
                    continue
                if "NOT_FOUND" in pesan or "404" in pesan:
                    # Model sudah tidak tersedia: buang dari daftar agar request berikutnya tidak lambat
                    _gemini_text_models_cache = [m for m in (_gemini_text_models_cache or []) if m != model_name]
                break
    return None


async def _tanya_llm(
    prompt: str, system: str, kelas: Optional[str] = None, json_mode: bool = False, max_tokens: int = 450,
) -> tuple[Optional[str], Optional[str]]:
    """Tanya AI generatif sesuai LLM_PRIORITAS. Return (jawaban, nama_sumber)."""
    for penyedia in LLM_PRIORITAS:
        if penyedia == "gemini" and gemini_client is not None:
            konteks = f"Siswa {kelas}. " if kelas else ""
            jawab = await _ask_gemini_text(f"{konteks}{prompt}", system, json_mode=json_mode, max_tokens=max_tokens)
            if jawab:
                return jawab, "gemini_teks"
        elif penyedia == "ollama":
            model = await _get_ollama_model()
            if model:
                jawab = await _ask_ollama(prompt, model=model, kelas=kelas, system=system,
                                          json_mode=json_mode, num_predict=max_tokens)
                if jawab:
                    return jawab, f"ollama_lokal:{model}"
    return None, None


async def _ask_ollama_vision(image_bytes: bytes, pertanyaan: str, model: str, kelas: Optional[str] = None) -> Optional[str]:
    """Panggil Ollama vision model untuk membaca gambar secara offline."""
    import base64
    img_b64 = base64.b64encode(image_bytes).decode("utf-8")
    konteks = f"Siswa kelas {kelas}. " if kelas else ""
    prompt = f"{konteks}Tolong jelaskan isi gambar atau soal berikut dalam bahasa Indonesia yang sederhana untuk anak SD: {pertanyaan}"
    payload = {
        "model": model,
        "prompt": prompt,
        "images": [img_b64],
        "stream": False,
        "options": {"num_predict": 250, "temperature": 0.4},
    }
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(f"{OLLAMA_BASE_URL}/api/generate", json=payload)
            if resp.status_code == 200:
                raw = resp.json().get("response", "").strip()
                return _clean_jawaban(raw) if raw else None
    except Exception:
        pass
    return None


# ============================================================================
# API ENDPOINTS
# ============================================================================

@app.get("/")
async def cek_status():
    ollama_model = await _get_ollama_model()
    return {
        "status": "aktif",
        "chatbot": "Defi (PRISMA)",
        "total_materi_csv": len(defi_local.df),
        "kategori_csv": defi_local.df["kategori"].unique().tolist(),
        "gemini_vision_aktif": gemini_client is not None,
        "ollama_aktif": ollama_model is not None,
        "ollama_model": ollama_model or "tidak terdeteksi",
        "ollama_base_url": OLLAMA_BASE_URL,
    }


def _lengkapi_respons(resp: dict, analisis: dict, scaffold: Optional[dict] = None) -> dict:
    """Tambahkan info panduan prompting & scaffolding ke setiap respons /chat."""
    resp["panduan_prompt"] = (
        {
            "jenis": analisis["jenis"],
            "tips": analisis["tips"],
            "contoh_perbaikan": analisis["contoh_perbaikan"],
        }
        if analisis.get("perlu_perbaikan") else None
    )
    resp["scaffolding"] = scaffold or {"aktif": False}
    return resp


def _info_scaffold(tingkat: int) -> dict:
    return {
        "aktif": True,
        "tingkat": tingkat,
        "jawaban_ditahan": tingkat < pedagogi.MAKS_TINGKAT_BANTUAN,
        "tingkat_berikutnya": min(tingkat + 1, pedagogi.MAKS_TINGKAT_BANTUAN),
        "keterangan": (
            "Defi memberi petunjuk dulu. Kirim tingkat_bantuan berikutnya (atau tanyakan lagi dengan id_sesi yang sama) "
            "untuk petunjuk lebih lanjut; pembahasan lengkap muncul di tingkat 3."
        ),
    }


def _respons_diluar_konteks_llm(teks: Optional[str], kategori: Optional[str]) -> dict:
    resp = pedagogi.respons_tolak("di_luar_materi_sd", teks or pedagogi._PESAN_TOLAK_LUNAK[0])
    resp["sumber"] = "guardrail_llm"
    resp["metadata"]["kategori"] = kategori or "umum"
    return resp


@app.post("/chat")
async def chat_teks(req: ChatTextRequest):
    """Endpoint utama: Hybrid Offline-First dengan guardrail & scaffolding.
    Jalur 0: Guardrail topik terlarang → Jalur 1: Kalkulator Dinamis → Jalur 1b: Guardrail di luar materi →
    Jalur 2: TF-IDF CSV (skor ≥ 0.35) → Jalur 3: AI generatif (Gemini/Ollama) → Jalur 4: Fallback ramah."""
    if not req.pertanyaan or not req.pertanyaan.strip():
        raise HTTPException(status_code=400, detail="Pertanyaan tidak boleh kosong.")

    pertanyaan = req.pertanyaan.strip()
    kelas = clean_param(req.kelas)
    kategori = clean_param(req.kategori)
    analisis = pedagogi.analisis_prompt(pertanyaan)

    # ── Jalur 0: Guardrail topik terlarang (konten dewasa, kekerasan, judi, dst) ──
    tolak = pedagogi.cek_konteks(pertanyaan, hanya_keras=True)
    if tolak:
        return _lengkapi_respons(tolak, {"perlu_perbaikan": False})

    # ── Scaffolding: tahan kunci jawaban untuk soal kuis / permintaan kunci ──
    scaffold = None
    tingkat = None
    if pedagogi.perlu_scaffolding(pertanyaan, req.mode, analisis):
        tingkat = pedagogi.tentukan_tingkat(req.tingkat_bantuan, clean_param(req.id_sesi), pertanyaan, pelacak_bantuan)
        scaffold = _info_scaffold(tingkat)

    # ── Jalur 0b: Soal kuis PRISMA yang ada di dataset → kunci SELALU ditahan ──
    # (kecuali mode "belajar_langsung", mis. untuk guru)
    tfidf_result = defi_local.search_tfidf(query=pertanyaan, kelas=kelas, kategori=kategori)
    meta_tfidf = tfidf_result.get("metadata") or {}
    if (
        tfidf_result.get("status") == "success"
        and tfidf_result.get("confidence", 0) >= 0.35
        and str(meta_tfidf.get("kategori", "")).lower() == "kuis"
        and (req.mode or "").lower() != "belajar_langsung"
    ):
        if tingkat is None:
            tingkat = pedagogi.tentukan_tingkat(req.tingkat_bantuan, clean_param(req.id_sesi), pertanyaan, pelacak_bantuan)
            scaffold = _info_scaffold(tingkat)
        tfidf_result["jawaban"] = _clean_jawaban(
            pedagogi.petunjuk_dari_pembahasan(_clean_jawaban(tfidf_result["jawaban"]), tingkat)
        )
        tfidf_result["sumber"] = "kuis_dataset_scaffolding"
        return _lengkapi_respons(tfidf_result, analisis, scaffold)

    # ── Jalur 1: Kalkulator Matematika Dinamis (0 ms, tanpa internet/LLM) ───
    math_result = solve_dynamic_math(pertanyaan, kelas=kelas)
    if math_result:
        if scaffold and tingkat < pedagogi.MAKS_TINGKAT_BANTUAN:
            meta = math_result["metadata"]
            a, b = meta["bilangan"]
            petunjuk = pedagogi.petunjuk_matematika(a, b, meta["operasi"])
            pembuka = "Yuk, kita kerjakan bersama! Defi kasih petunjuk dulu ya, jawabannya kamu temukan sendiri. "
            isi = " ".join(f"Petunjuk {i + 1}: {p}" for i, p in enumerate(petunjuk[:tingkat]))
            math_result["jawaban"] = _clean_jawaban(pembuka + isi + " Coba hitung, lalu cek jawabanmu ke Defi!")
            math_result["sumber"] = "kalkulator_matematika_scaffolding"
        return _lengkapi_respons(math_result, analisis, scaffold)

    # ── Jalur 1b: Guardrail di luar materi SD (game, gosip, pacaran, politik, dst) ──
    tolak = pedagogi.cek_konteks(pertanyaan)
    if tolak:
        return _lengkapi_respons(tolak, {"perlu_perbaikan": False})

    # ── Jalur 2: TF-IDF Lokal dari dataset CSV (hasil sudah dihitung di Jalur 0b) ──
    tfidf_kuat = tfidf_result.get("status") == "success" and tfidf_result.get("confidence", 0) >= 0.35
    # Mode biasa: jika skor TF-IDF cukup tinggi, langsung kembalikan (cepat < 10 ms)
    if tfidf_kuat and not scaffold:
        tfidf_result["jawaban"] = _clean_jawaban(tfidf_result["jawaban"])
        return _lengkapi_respons(tfidf_result, analisis)

    # ── Jalur 3: AI generatif (Gemini teks / Ollama lokal) dengan guardrail ──
    prompt_llm = analisis["pertanyaan_diperjelas"] if analisis.get("perlu_perbaikan") else pertanyaan
    system = DEFI_OLLAMA_SYSTEM
    if scaffold:
        system += " " + pedagogi.instruksi_scaffolding(tingkat)
    jawaban_llm, sumber_llm = await _tanya_llm(prompt_llm, system, kelas=kelas)
    if jawaban_llm:
        jawaban_llm, diluar = pedagogi.periksa_jawaban_llm(jawaban_llm)
        if diluar:
            return _lengkapi_respons(_respons_diluar_konteks_llm(jawaban_llm, kategori), {"perlu_perbaikan": False})
        nama_sumber, _, model = sumber_llm.partition(":")
        return _lengkapi_respons({
            "sumber": nama_sumber,
            "status": "success",
            "confidence": 1.0,
            "jawaban": jawaban_llm,
            "metadata": {
                "id_data": "GEMINI_TEXT" if nama_sumber == "gemini_teks" else "OLLAMA_LOCAL",
                "kelas": kelas or "Semua Kelas",
                "kategori": kategori or "umum",
                "topik": pertanyaan[:80],
                "model_digunakan": model or "gemini",
            },
        }, analisis, scaffold)

    # ── Jalur 3b: Scaffolding offline tanpa AI generatif ─────────────────────
    if scaffold:
        konsep = None
        if tfidf_result.get("confidence", 0) >= 0.15:
            terdekat = defi_local.search_tfidf(query=pertanyaan, kelas=kelas, kategori=kategori, threshold=0.0)
            konsep_penuh = _clean_jawaban(terdekat.get("jawaban") or "")
            konsep = konsep_penuh if tingkat >= 3 else re.split(r"(?<=[.!?])\s", konsep_penuh)[0]
        return _lengkapi_respons({
            "sumber": "scaffolding_lokal",
            "status": "success",
            "confidence": round(float(tfidf_result.get("confidence", 0)), 3),
            "jawaban": _clean_jawaban(pedagogi.petunjuk_umum_offline(
                pertanyaan, tingkat, konsep=konsep, pilihan_ganda=analisis.get("pilihan_ganda", False))),
            "metadata": tfidf_result.get("metadata"),
        }, analisis, scaffold)

    # ── Jalur 4: Fallback Aman ────────────────────────────────────────────────
    # Jika skor TF-IDF >= 0.15, kembalikan jawaban terdekat dari CSV
    if tfidf_result.get("confidence", 0) >= 0.15 and tfidf_result.get("status") in ("success", "not_found"):
        fallback_tfidf = defi_local.search_tfidf(
            query=pertanyaan, kelas=kelas, kategori=kategori, threshold=0.0
        )
        if fallback_tfidf.get("jawaban"):
            fallback_tfidf["jawaban"] = _clean_jawaban(fallback_tfidf["jawaban"])
            if str((fallback_tfidf.get("metadata") or {}).get("kategori", "")).lower() == "kuis" \
                    and (req.mode or "").lower() != "belajar_langsung":
                # Jangan bocorkan kunci soal kuis lewat jawaban "terdekat"
                fallback_tfidf["jawaban"] = _clean_jawaban(
                    pedagogi.petunjuk_dari_pembahasan(fallback_tfidf["jawaban"], 1))
            fallback_tfidf["status"] = "partial"
            return _lengkapi_respons(fallback_tfidf, analisis)

    # Fallback terakhir: pesan ramah tanpa HTTP 500
    return _lengkapi_respons({
        "sumber": "lokal_csv",
        "status": "not_found",
        "confidence": 0.0,
        "jawaban": (
            "Halo! Defi belum menemukan materi yang cocok untuk pertanyaan itu. "
            "Coba tanyakan topik pelajaran SD seperti matematika, membaca, menulis, atau IPA ya! "
            "Atau unggah foto soalnya agar Defi bisa membantu lebih baik. Semangat belajar!"
        ),
        "metadata": None,
    }, analisis)


DEFAULT_VISION_MODELS = [
    "gemini-3.1-flash-lite",  # Model utama: paling cepat, latensi rendah
    "gemini-3.8-flash",       # Cadangan pertama
    "gemini-3.5-flash",
    "gemini-2.5-flash",
]


def is_connection_error(e: Exception) -> bool:
    """Mendeteksi apakah error disebabkan oleh masalah koneksi internet atau resolusi DNS.
    PENTING: asyncio.TimeoutError adalah subclass OSError di Python 3.11+ — wajib dikecualikan
    agar timeout tidak salah dianggap sebagai error jaringan offline.
    """
    # Kecualikan timeout — bukan error koneksi, tapi lambatnya server
    if isinstance(e, (asyncio.TimeoutError, TimeoutError)):
        return False

    # 1. Tipe exception bawaan Python untuk socket, jaringan, dan OS error
    if isinstance(e, (socket.gaierror, ConnectionError, OSError)):
        return True

    # 2. Periksa nama class exception (misal ConnectError, NetworkError dari httpx/SDK)
    cls_names = {cls.__name__ for cls in type(e).__mro__}
    if any(name in cls_names for name in ("ConnectError", "ConnectionError", "NetworkError", "ConnectTimeout")):
        return True

    # 3. Periksa exception bersarang (__cause__ atau __context__)
    cause = getattr(e, "__cause__", None)
    if cause and isinstance(cause, Exception) and is_connection_error(cause):
        return True
    context = getattr(e, "__context__", None)
    if context and isinstance(context, Exception) and is_connection_error(context):
        return True

    # 4. Periksa indikator teks pesan error
    msg = str(e).lower()
    offline_indicators = [
        "getaddrinfo failed",
        "connecterror",
        "name or service not known",
        "nodename nor servname provided",
        "failed to resolve",
        "temporary failure in name resolution",
        "connection refused",
        "network is unreachable",
        "network unreachable",
        "no route to host",
        "cannot connect",
    ]
    return any(ind in msg for ind in offline_indicators)


def is_transient_error(e: Exception) -> bool:
    """Mendeteksi apakah error adalah error sementara (503 UNAVAILABLE, 429 RATE LIMIT, kuota penuh)."""
    if is_connection_error(e):
        return False
    msg = str(e).lower()
    code = getattr(e, "code", None) or getattr(e, "status_code", None)
    if code in (503, 429, 500, 502, 504):
        return True
    indicators = [
        "503", "unavailable", "429", "resource_exhausted", "quota",
        "overloaded", "high demand", "busy", "rate limit", "temporarily",
        "try again later", "server error"
    ]
    return any(ind in msg for ind in indicators)


def get_candidate_vision_models() -> list[str]:
    """Mengambil daftar model vision prioritas dari gemini_client.models.list() dengan fallback aman."""
    models = ["gemini-3.8-flash"]
    try:
        if gemini_client:
            available = gemini_client.models.list()
            for m in available:
                name = getattr(m, "name", "") or ""
                model_id = name.replace("models/", "")
                actions = getattr(m, "supported_actions", []) or []
                if "generateContent" in actions and "flash" in model_id.lower() and "image" not in model_id.lower():
                    if model_id not in models:
                        models.append(model_id)
    except Exception:
        pass

    for fallback in DEFAULT_VISION_MODELS:
        if fallback not in models:
            models.append(fallback)

    return models


@app.post("/chat-foto")
async def chat_dengan_foto(
    foto: UploadFile = File(..., description="File gambar/foto dari siswa (JPG, PNG, WEBP)"),
    pertanyaan: str = Form("Tolong jelaskan isi gambar atau cara mengerjakan soal pada foto ini ya, Defi!"),
    kelas: Optional[str] = Form(None),
    mode: Optional[str] = Form(None),
    tingkat_bantuan: Optional[int] = Form(None),
    id_sesi: Optional[str] = Form(None),
):
    """Endpoint khusus saat siswa mengunggah foto (menggunakan Gemini Flash Vision dengan Auto-Retry & Fallback)."""
    # Guardrail pada teks pertanyaan sebelum memanggil model vision
    tolak = pedagogi.cek_konteks(pertanyaan or "")
    if tolak:
        return tolak

    if gemini_client is None:
        raise HTTPException(
            status_code=503,
            detail="GEMINI_API_KEY belum diatur di file .env. Isi API key terlebih dahulu untuk fitur upload foto.",
        )

    allowed_types = ["image/jpeg", "image/png", "image/webp", "image/heic"]
    if foto.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"Format file '{foto.content_type}' tidak didukung. Gunakan foto JPG, PNG, atau WEBP.",
        )

    image_bytes = await foto.read()
    if len(image_bytes) > 10 * 1024 * 1024:  # Batas ukuran awal 10 MB sebelum kompresi
        raise HTTPException(status_code=400, detail="Ukuran foto maksimal 10 MB ya.")

    # ── Timer tahap kompresi ─────────────────────────────────────────────────
    t_start = time.monotonic()

    # Kompresi & Resize otomatis menggunakan Pillow (max 1024px, JPEG 80%)
    try:
        compressed_bytes = compress_and_resize_image(image_bytes, max_dim=1024, quality=80)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Gagal memproses gambar: {str(e)}")

    t_kompresi = time.monotonic() - t_start

    # Sanitasi input kelas dari Swagger UI ('string' / '')
    kelas = clean_param(kelas)
    konteks_kelas = f"Siswa ini berada di tingkat {kelas}. " if kelas else ""
    prompt_user = f"{konteks_kelas}Pertanyaan siswa: {pertanyaan}"

    # ── Scaffolding foto soal: tahan kunci jawaban kecuali mode belajar_langsung ──
    import hashlib
    sistem_vision = DEFI_VISION_SYSTEM_PROMPT
    scaffold_info = {"aktif": False}
    if (clean_param(mode) or "").lower() != "belajar_langsung":
        kunci_foto = hashlib.sha1(compressed_bytes).hexdigest() + (pertanyaan or "")
        tingkat = pedagogi.tentukan_tingkat(tingkat_bantuan, clean_param(id_sesi), kunci_foto, pelacak_bantuan)
        wajib = (clean_param(mode) or "").lower() == "kuis" or pedagogi.minta_kunci(pertanyaan or "")
        syarat = "" if wajib else (
            "Terapkan aturan berikut HANYA jika gambar berisi soal latihan, kuis, PR, atau ujian; "
            "jika gambar berisi materi bacaan atau catatan, jelaskan seperti biasa. "
        )
        sistem_vision += "\n" + syarat + pedagogi.instruksi_scaffolding(tingkat)
        scaffold_info = _info_scaffold(tingkat)
        scaffold_info["bersyarat"] = not wajib

    # ── Konfigurasi cepat: thinking_budget=0, max_output_tokens=450 ──────────
    config_args = {
        "system_instruction": sistem_vision,
        "temperature": 0.4,
        "max_output_tokens": 450,
    }

    # Matikan thinking overhead jika SDK mendukung ThinkingConfig
    if hasattr(types, "ThinkingConfig"):
        try:
            config_args["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        except Exception:
            pass

    try:
        gen_config = types.GenerateContentConfig(**config_args)
    except Exception:
        config_args.pop("thinking_config", None)
        gen_config = types.GenerateContentConfig(**config_args)

    # ── Auto-Retry & Fallback Model jika terkena 503 / 429 ───────────────────
    candidate_models = get_candidate_vision_models()
    target_models = candidate_models[:4]

    response_text = None
    used_model = None
    last_error = None
    all_busy = True
    is_offline = False

    t_api_start = time.monotonic()

    for model_name in target_models:
        for attempt in range(2):  # Maksimal 2x percobaan per model
            try:
                # Async native (aio) dengan timeout 15 detik per percobaan
                response = await asyncio.wait_for(
                    gemini_client.aio.models.generate_content(
                        model=model_name,
                        contents=[
                            types.Part.from_bytes(data=compressed_bytes, mime_type="image/jpeg"),
                            prompt_user,
                        ],
                        config=gen_config,
                    ),
                    timeout=15.0,
                )
                if response and response.text:
                    response_text = response.text
                    used_model = model_name
                    break
            except (asyncio.TimeoutError, TimeoutError) as e:
                # Timeout bukan error jaringan — anggap transient, coba model berikutnya
                last_error = e
                print(f"[TIMER] Timeout {attempt+1}/2 pada model {model_name}")
                break  # Langsung ke model cadangan berikutnya
            except Exception as e:
                last_error = e
                # Cek jika error koneksi internet / kegagalan resolusi DNS
                if is_connection_error(e):
                    is_offline = True
                    all_busy = False
                    break
                if is_transient_error(e):
                    # Jika 503 / 429, tunggu 1.5 detik lalu coba lagi (hanya 1x)
                    if attempt < 1:
                        await asyncio.sleep(1.5)
                        continue
                    else:
                        break
                else:
                    all_busy = False
                    break

        if response_text or is_offline:
            break

    # ── Log waktu eksekusi ────────────────────────────────────────────────────
    t_api = time.monotonic() - t_api_start
    t_total = time.monotonic() - t_start
    print(f"[TIMER] Kompresi: {t_kompresi:.2f}s | Gemini API: {t_api:.2f}s | Total: {t_total:.2f}s | Model: {used_model or 'none'}")

    if response_text:
        bersih, diluar = pedagogi.periksa_jawaban_llm(response_text)
        if diluar:
            return _respons_diluar_konteks_llm(_clean_jawaban(bersih), None)
        return {
            "sumber": "gemini_vision",
            "status": "success",
            "jawaban": re.sub(r'\s+', ' ', bersih).strip().replace('"', "'"),
            "scaffolding": scaffold_info,
            "metadata": {
                "nama_file": foto.filename,
                "kelas": kelas or "Semua Kelas",
                "model_digunakan": used_model,
            },
        }

    # Penanganan error koneksi internet / DNS (socket.gaierror, ConnectError, OSError, atau "getaddrinfo failed")
    if is_offline or (last_error and is_connection_error(last_error)):
        # Coba Ollama Vision offline jika tersedia
        ollama_vision_model = await _get_ollama_vision_model()
        if ollama_vision_model:
            ollama_resp = await _ask_ollama_vision(
                compressed_bytes, pertanyaan, model=ollama_vision_model, kelas=kelas
            )
            if ollama_resp:
                return {
                    "sumber": "ollama_vision_lokal",
                    "status": "success",
                    "jawaban": ollama_resp,
                    "metadata": {
                        "nama_file": foto.filename,
                        "kelas": kelas or "Semua Kelas",
                        "model_digunakan": ollama_vision_model,
                    },
                }
        # Tidak ada model vision lokal — pesan ramah
        return {
            "sumber": "gemini_vision",
            "status": "offline",
            "jawaban": (
                "Waduh, koneksi internet Defi sedang terputus nih! "
                "Coba periksa jaringan Wi-Fi atau internetmu dulu ya, lalu kirim ulang fotonya! "
                "Atau minta gurumu untuk mengaktifkan Ollama Vision lokal agar Defi bisa baca foto tanpa internet."
            ),
            "metadata": {
                "nama_file": foto.filename,
                "kelas": kelas or "Semua Kelas",
            },
        }

    # Graceful Fallback: jika seluruh model Gemini mengalami 503 / UNAVAILABLE / 429
    if all_busy or (last_error and is_transient_error(last_error)):
        return {
            "sumber": "gemini_vision",
            "status": "busy",
            "jawaban": (
                "Waduh, mata Defi sedang ramai dipakai banyak teman belajar nih! "
                "Tunggu sekitar 5 detik lalu kirim ulang fotonya ya, Defi siap bantu!"
            ),
            "metadata": {
                "nama_file": foto.filename,
                "kelas": kelas or "Semua Kelas",
            },
        }

    # Error permanen lainnya
    raise HTTPException(status_code=500, detail=f"Gagal memproses foto dengan Gemini API: {str(last_error)}")


@app.post("/reload-dataset")
def reload_dataset():
    """Muat ulang dataset CSV (utama + tambahan) setelah data diperbarui."""
    defi_local.load_dataset()
    return {
        "message": "Dataset berhasil dimuat ulang!",
        "total_materi": len(defi_local.df),
        "rincian_kategori": defi_local.df["kategori"].value_counts().to_dict(),
    }


# ============================================================================
# PANDUAN PROMPTING
# ============================================================================

class CekPromptRequest(BaseModel):
    pertanyaan: str


@app.get("/panduan-prompting")
def panduan_prompting():
    """Panduan singkat cara bertanya ke Defi (untuk ditampilkan UI sebagai kartu/tooltip)."""
    return pedagogi.PANDUAN_PROMPTING


@app.post("/cek-prompt")
def cek_prompt(req: CekPromptRequest):
    """Periksa pertanyaan SEBELUM dikirim (mis. saat siswa mengetik) dan beri saran perbaikan."""
    hasil = pedagogi.analisis_prompt(req.pertanyaan)
    return {
        "perlu_perbaikan": hasil["perlu_perbaikan"],
        "jenis": hasil["jenis"],
        "tips": hasil["tips"],
        "contoh_perbaikan": hasil["contoh_perbaikan"],
        "terdeteksi_soal": hasil["terdeteksi_soal"],
    }


# ============================================================================
# BANK SOAL OTOMATIS & KUIS DENGAN SCAFFOLDING
# ============================================================================

DEFI_TOKEN_GURU = os.getenv("DEFI_TOKEN_GURU", "").strip()

DEFI_BANK_SOAL_SYSTEM = (
    "Kamu adalah penyusun soal latihan untuk siswa SD di Indonesia (Kurikulum Merdeka). "
    "Buat soal yang benar secara fakta, sesuai usia, bahasa Indonesia sederhana, dan tidak ambigu. "
    "Setiap pilihan ganda harus punya tepat satu jawaban benar. Petunjuk tidak boleh menyebut jawaban. "
    "Balas HANYA dengan JSON valid. " + pedagogi.ATURAN_GUARDRAIL_LLM
)


class BankSoalRequest(BaseModel):
    topik: str                                   # Contoh: "perkalian", "fotosintesis", "ide pokok"
    kelas: Optional[str] = None                  # Contoh: "Kelas 4"
    jumlah: int = Field(5, ge=1, le=20)
    tipe: str = "pilihan_ganda"                  # pilihan_ganda | isian | campuran
    tingkat: str = "sedang"                      # mudah | sedang | sulit
    mode_guru: bool = False                      # True = sertakan kunci (butuh header X-Token-Guru)


def _validasi_soal_llm(data: dict, tipe_diminta: str, jumlah: int) -> list[dict]:
    daftar = data.get("soal") if isinstance(data, dict) else data
    if not isinstance(daftar, list):
        return []
    hasil = []
    for item in daftar:
        if not isinstance(item, dict):
            continue
        tanya = str(item.get("pertanyaan", "")).strip()
        kunci = str(item.get("kunci", "")).strip()
        if not tanya or not kunci:
            continue
        pilihan = item.get("pilihan")
        tipe = "pilihan_ganda" if isinstance(pilihan, dict) and pilihan else "isian"
        if tipe_diminta in ("pilihan_ganda", "isian") and tipe != tipe_diminta:
            continue
        if tipe == "pilihan_ganda":
            pilihan = {str(k).strip().upper()[:1]: str(v).strip() for k, v in pilihan.items()}
            kunci = kunci.strip().upper()[:1]
            if kunci not in pilihan or len(pilihan) < 3:
                continue
        else:
            pilihan = None
        petunjuk = [str(p) for p in (item.get("petunjuk") or []) if str(p).strip()][:3]
        while len(petunjuk) < 3:
            petunjuk.append(petunjuk[-1] if petunjuk else "Baca soalnya pelan-pelan dan cari kata kuncinya.")
        hasil.append({
            "nomor": len(hasil) + 1,
            "tipe": tipe,
            "materi": str(item.get("materi", "")) or None,
            "pertanyaan": tanya,
            "pilihan": pilihan,
            "kunci": kunci,
            "nilai_benar": kunci,
            "pembahasan": str(item.get("pembahasan", "")).strip() or f"Jawaban yang benar adalah {kunci}.",
            "petunjuk": petunjuk,
        })
        if len(hasil) >= jumlah:
            break
    return hasil


async def _bank_soal_llm(req: BankSoalRequest, kelas: Optional[str]) -> tuple[list[dict], Optional[str]]:
    import json
    format_tipe = {
        "pilihan_ganda": "pilihan ganda 4 opsi (A-D)",
        "isian": "isian singkat (jawaban satu kata/angka/frasa pendek)",
        "campuran": "campuran pilihan ganda 4 opsi (A-D) dan isian singkat",
    }.get(req.tipe, "pilihan ganda 4 opsi (A-D)")
    prompt = (
        f"Buat {req.jumlah} soal {format_tipe} tentang '{req.topik}' untuk siswa {kelas or 'SD'} "
        f"dengan tingkat kesulitan {req.tingkat}. Format JSON: "
        '{"soal":[{"materi":"subtopik","pertanyaan":"...","pilihan":{"A":"...","B":"...","C":"...","D":"..."} '
        'atau null untuk isian,"kunci":"huruf pilihan benar atau jawaban isian","pembahasan":"penjelasan singkat ramah anak",'
        '"petunjuk":["petunjuk 1 ringan tanpa jawaban","petunjuk 2 lebih spesifik tanpa jawaban","petunjuk 3 hampir menjawab tanpa menyebut jawaban"]}]}'
    )
    teks, sumber = await _tanya_llm(prompt, DEFI_BANK_SOAL_SYSTEM, kelas=None, json_mode=True,
                                     max_tokens=min(4000, 350 * req.jumlah + 300))
    if not teks:
        return [], None
    if pedagogi.PENANDA_LLM_DILUAR.lower() in teks.lower():
        return [], "diluar_konteks"
    teks = re.sub(r"^```(?:json)?|```$", "", teks.strip(), flags=re.MULTILINE).strip()
    try:
        data = json.loads(teks)
    except Exception:
        m = re.search(r"\{.*\}", teks, flags=re.DOTALL)
        try:
            data = json.loads(m.group()) if m else {}
        except Exception:
            data = {}
    return _validasi_soal_llm(data, req.tipe, req.jumlah), sumber


@app.post("/bank-soal")
async def buat_bank_soal(req: BankSoalRequest, x_token_guru: Optional[str] = Header(None)):
    """Buat bank soal otomatis (di luar dataset) lalu simpan sebagai sesi kuis.
    Kunci jawaban DITAHAN di server; siswa menjawab lewat /kuis/jawab dan dapat petunjuk bertahap."""
    topik = (req.topik or "").strip()
    if not topik:
        raise HTTPException(status_code=400, detail="Topik soal tidak boleh kosong.")
    if req.mode_guru and (not DEFI_TOKEN_GURU or x_token_guru != DEFI_TOKEN_GURU):
        raise HTTPException(
            status_code=403,
            detail="Mode guru butuh header X-Token-Guru yang cocok dengan DEFI_TOKEN_GURU di .env.",
        )

    tolak = pedagogi.cek_konteks(topik)
    if tolak:
        return tolak

    kelas = clean_param(req.kelas)
    tipe = req.tipe if req.tipe in ("pilihan_ganda", "isian", "campuran") else "pilihan_ganda"
    tingkat = req.tingkat if req.tingkat in ("mudah", "sedang", "sulit") else "sedang"
    req.tipe, req.tingkat = tipe, tingkat

    # 1. Matematika operasi hitung: generator prosedural (offline, kunci pasti benar)
    soal = pedagogi.buat_bank_soal_matematika(topik, kelas, req.jumlah, tingkat, tipe, PENJELAS_MATEMATIKA)
    sumber = "generator_matematika" if soal else None

    # 2. Topik lain: AI generatif (Gemini/Ollama) di luar dataset kurikulum
    if not soal:
        soal, sumber = await _bank_soal_llm(req, kelas)
        if sumber == "diluar_konteks":
            return pedagogi.respons_tolak("di_luar_materi_sd", pedagogi._PESAN_TOLAK_LUNAK[0])
        if sumber:
            sumber = sumber.partition(":")[0]

    # 3. Offline tanpa AI: soal uraian dari materi dataset yang paling relevan
    if not soal:
        baris = defi_local.cari_banyak(topik, kelas=kelas, top_k=req.jumlah)
        soal = pedagogi.soal_dari_dataset(baris, kelas)
        sumber = "dataset_lokal" if soal else None

    if not soal:
        return {
            "status": "not_found",
            "jawaban": (
                f"Maaf ya, Defi belum bisa membuat soal tentang '{topik}' sekarang. "
                "Coba topik lain seperti perkalian, pecahan, fotosintesis, atau ide pokok, "
                "atau aktifkan koneksi internet agar Defi bisa membuat soal lebih beragam."
            ),
        }

    info = {"topik": topik, "kelas": kelas or "Semua Kelas", "tipe": tipe, "tingkat": tingkat, "sumber": sumber}
    id_kuis = penyimpanan_kuis.simpan(soal, info)
    return {
        "status": "success",
        "id_kuis": id_kuis,
        "sumber": sumber,
        "info": info,
        "jumlah_soal": len(soal),
        "pesan": "Soal siap! Kerjakan satu per satu ya. Kalau salah, Defi kasih petunjuk dulu sebelum pembahasan.",
        "soal": soal if req.mode_guru else [pedagogi.soal_untuk_siswa(s) for s in soal],
    }


class JawabKuisRequest(BaseModel):
    id_kuis: str
    nomor: int
    jawaban: str


class PetunjukKuisRequest(BaseModel):
    id_kuis: str
    nomor: int


def _ambil_kuis_atau_404(id_kuis: str) -> dict:
    kuis = penyimpanan_kuis.ambil(id_kuis)
    if not kuis:
        raise HTTPException(status_code=404, detail="Kuis tidak ditemukan atau sudah kedaluwarsa. Buat soal baru ya.")
    return kuis


@app.get("/kuis/{id_kuis}")
def lihat_kuis(id_kuis: str):
    """Ambil soal kuis (tanpa kunci) beserta progres siswa."""
    kuis = _ambil_kuis_atau_404(id_kuis)
    return {
        "id_kuis": id_kuis,
        "info": kuis["info"],
        "soal": [pedagogi.soal_untuk_siswa(s) for s in kuis["soal"]],
        "ringkasan": pedagogi.ringkasan_kuis(kuis),
    }


@app.post("/kuis/jawab")
def jawab_kuis(req: JawabKuisRequest):
    """Periksa jawaban siswa. Salah → petunjuk bertahap (maks. 3); setelah itu baru pembahasan & kunci."""
    kuis = _ambil_kuis_atau_404(req.id_kuis)
    hasil = pedagogi.proses_jawaban_kuis(kuis, req.nomor, req.jawaban)
    if hasil.get("status") == "error":
        raise HTTPException(status_code=404, detail=hasil["pesan"])
    hasil["jawaban"] = _clean_jawaban(hasil["jawaban"])
    hasil["ringkasan"] = pedagogi.ringkasan_kuis(kuis)
    return hasil


@app.post("/kuis/petunjuk")
def petunjuk_kuis(req: PetunjukKuisRequest):
    """Minta petunjuk berikutnya tanpa menjawab (kunci tetap ditahan)."""
    kuis = _ambil_kuis_atau_404(req.id_kuis)
    hasil = pedagogi.ambil_petunjuk_kuis(kuis, req.nomor)
    if hasil.get("status") == "error":
        raise HTTPException(status_code=404, detail=hasil["pesan"])
    return hasil
