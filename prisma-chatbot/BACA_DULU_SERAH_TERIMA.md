# BACA DULU – Perbaikan Chatbot Defi v2.1 (PRISMA)

Ini **perbaikan dari chatbot Defi yang sudah ada** (bukan AI baru). Kode lama (`main.py`) tetap jadi dasarnya,
lalu ditambah fitur-fitur berikut:

1. **Pagar topik**: Defi menolak dengan ramah pertanyaan di luar materi SD, termasuk pertanyaan tentang kode,
   sistem, dan cara kerja website di balik layar.
2. **Pengetahuan lebih luas + bank soal otomatis**: materi baru, jawaban Gemini untuk pertanyaan di luar dataset,
   dan pembuat soal latihan dari topik apa saja.
3. **Panduan cara bertanya**: rumus TANYA dan tips saat siswa menyalin soal mentah.
4. **Kunci jawaban ditahan**: siswa dipandu dengan petunjuk bertahap dulu sebelum pembahasan.
5. **Tampilan baru pakai Streamlit**, menggantikan halaman Swagger (`/docs`) yang sekarang dimatikan.

## Isi paket

| File | Fungsi |
|---|---|
| `streamlit_app.py` | **BARU** – tampilan untuk siswa (chat, unggah foto, latihan soal, cara bertanya) |
| `main.py` | Otak chatbot Defi (kode lama yang diperbaiki) |
| `defi_pedagogi.py` | **BARU** – logika penolakan topik, panduan bertanya, petunjuk bertahap, bank soal |
| `data/dataset.csv` | Dataset materi lama (tidak diubah) |
| `data/pengetahuan_umum.csv` | **BARU** – 25 materi IPAS, Pancasila, B. Inggris, kesehatan, dll |
| `.env.example` | Contoh pengaturan (ada variabel baru) |
| `_verify_v21.py` | Tes otomatis fitur baru (61 skenario, jalan tanpa internet) |
| `_verify.py` | Tes lama |
| `README_API.md` | Dokumentasi teknis API |

## Cara menjalankan (sekitar 5 menit)

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   |   source .venv/bin/activate (Linux/Mac)
pip install -r requirements.txt
copy .env.example .env            # Windows   |   cp .env.example .env
```

Isi `.env`:
- `GEMINI_API_KEY` → **minta ke pemilik proyek lewat chat pribadi** (sengaja tidak disertakan, jangan di-upload ke GitHub).
- Variabel lain boleh dibiarkan default.

Cek, lalu jalankan tampilannya:
```bash
python _verify_v21.py              # harus muncul: HASIL: SEMUA LULUS
streamlit run streamlit_app.py
```
Buka `http://localhost:8501`. Ada 3 tab:
- **Tanya Defi** – chat, unggah foto soal, tombol "Beri petunjuk lagi", tips cara bertanya.
- **Latihan Soal** – buat soal dari topik apa saja; jawaban salah diberi petunjuk, pembahasan muncul setelah beberapa kali mencoba.
- **Cara Bertanya** – panduan rumus TANYA dan pemeriksa pertanyaan.

Pengaturan kelas dan "Mode latihan kuis" ada di sidebar kiri.

## Memasang ke website prisma.id

Streamlit adalah aplikasi web tersendiri. Pilihan memasangnya:
1. **Jalankan di server** dengan `streamlit run streamlit_app.py --server.port 8501 --server.headless true`,
   lalu arahkan subdomain (mis. `defi.prisma.id`) ke port itu lewat reverse proxy (Nginx/Caddy).
2. **Tampilkan di dalam halaman prisma.id** dengan iframe:
   ```html
   <iframe src="https://defi.prisma.id/?embed=true" width="100%" height="800" style="border:0"></iframe>
   ```
3. Atau deploy ke **Streamlit Community Cloud** dari repo GitHub (isi `GEMINI_API_KEY` di menu *Secrets*, bukan di kode).

## Catatan penting

- Jika server lama (FastAPI/uvicorn) masih dipakai aplikasi lain, tetap bisa: semua endpoint lama kompatibel.
  Agar Streamlit memakai server itu, isi `DEFI_API_URL=http://alamat-server:8000` di `.env`.
- Swagger (`/docs`) dimatikan. Jika developer butuh untuk debugging, isi `DEFI_TAMPILKAN_DOCS=1`.
- Data latihan soal disimpan di memori: hilang jika server restart, kedaluwarsa 6 jam.
- Jangan pernah menaruh `GEMINI_API_KEY` di kode yang bisa dilihat publik.
- Daftar kata yang ditolak bisa ditambah di `defi_pedagogi.py` (`TOPIK_TERLARANG_KERAS`, `TOPIK_DILUAR_LUNAK`, `POLA_RAHASIA_SISTEM`).
