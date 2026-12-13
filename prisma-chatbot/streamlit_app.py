"""
Tampilan Streamlit untuk Chatbot Defi (PRISMA)
=============================================
Menggantikan halaman Swagger (/docs) sebagai tampilan yang dipakai siswa.

Cara menjalankan (dari folder proyek):
    streamlit run streamlit_app.py

Mode koneksi:
  - Default (lokal): Streamlit langsung memakai main.py di folder yang sama, tanpa perlu menjalankan uvicorn.
  - Server terpisah: isi variabel lingkungan DEFI_API_URL (mis. http://localhost:8000) agar Streamlit
    memanggil API FastAPI yang sudah berjalan.
"""

import os
import sys
import uuid

import streamlit as st

FOLDER = os.path.dirname(os.path.abspath(__file__))
API_URL = os.getenv("DEFI_API_URL", "").strip().rstrip("/")

st.set_page_config(page_title="Defi - Teman Belajar PRISMA", page_icon="🦉", layout="wide")

st.markdown(
    """
    <style>
    .block-container {padding-top: 1.5rem; max-width: 1100px;}
    .defi-hero {background: linear-gradient(135deg, #e0f2fe 0%, #fef3c7 100%); border-radius: 16px;
                padding: 18px 22px; margin-bottom: 14px; color: #1e293b;}
    .defi-hero h1 {font-size: 1.7rem; margin: 0 0 4px 0; color: #0f172a;}
    .defi-hero p {margin: 0; font-size: 1rem; color: #334155;}
    .tanya-huruf {font-size: 2rem; font-weight: 800; color: #0284c7; line-height: 1;}
    div[data-testid="stChatMessage"] p {font-size: 1.05rem; line-height: 1.6;}
    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================================
# KONEKSI KE OTAK DEFI (main.py)
# ============================================================================

@st.cache_resource(show_spinner="Defi sedang bersiap...")
def ambil_klien():
    if API_URL:
        import httpx
        return httpx.Client(base_url=API_URL, timeout=90.0)
    # Mode lokal: jalankan main.py di dalam proses Streamlit (path data relatif ke folder proyek)
    os.chdir(FOLDER)
    if FOLDER not in sys.path:
        sys.path.insert(0, FOLDER)
    import main
    from fastapi.testclient import TestClient
    return TestClient(main.app)


def panggil(method: str, path: str, **kwargs) -> tuple[int, dict]:
    try:
        r = ambil_klien().request(method, path, **kwargs)
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, {"detail": r.text}
    except Exception as e:
        return 0, {"detail": f"Tidak bisa terhubung ke server Defi: {e}"}


# ============================================================================
# STATE SESI
# ============================================================================

ss = st.session_state
ss.setdefault("id_sesi", uuid.uuid4().hex)
ss.setdefault("pesan", [])            # riwayat chat: {peran, teks, gambar, respons, pertanyaan}
ss.setdefault("kuis", None)           # bank soal aktif
ss.setdefault("umpan_balik", {})      # nomor soal -> respons /kuis/*
ss.setdefault("ringkasan", None)

PILIHAN_KELAS = ["Semua kelas"] + [f"Kelas {i}" for i in range(1, 7)]


def kelas_terpilih():
    return None if ss.get("kelas", "Semua kelas") == "Semua kelas" else ss["kelas"]


def mode_terpilih():
    return "kuis" if ss.get("mode_kuis") else None


# ============================================================================
# AKSI CHAT
# ============================================================================

def kirim_chat(pertanyaan: str, tingkat: int | None = None, tampilkan_pertanyaan: bool = True):
    pertanyaan = (pertanyaan or "").strip()
    if not pertanyaan:
        return
    if tampilkan_pertanyaan:
        ss.pesan.append({"peran": "user", "teks": pertanyaan})
    body = {"pertanyaan": pertanyaan, "kelas": kelas_terpilih(), "mode": mode_terpilih(), "id_sesi": ss.id_sesi}
    if tingkat:
        body["tingkat_bantuan"] = tingkat
    kode, data = panggil("POST", "/chat", json=body)
    if kode != 200:
        data = {"jawaban": "Maaf, Defi sedang mengalami gangguan. Coba lagi sebentar ya!", "status": "error"}
    ss.pesan.append({"peran": "assistant", "teks": data.get("jawaban", ""), "respons": data, "pertanyaan": pertanyaan})


def kirim_foto(berkas, pertanyaan: str):
    teks = (pertanyaan or "").strip() or "Tolong jelaskan isi gambar atau cara mengerjakan soal pada foto ini ya, Defi!"
    isi = berkas.getvalue()
    ss.pesan.append({"peran": "user", "teks": teks, "gambar": isi})
    form = {"pertanyaan": teks, "id_sesi": ss.id_sesi}
    if kelas_terpilih():
        form["kelas"] = kelas_terpilih()
    if mode_terpilih():
        form["mode"] = mode_terpilih()
    kode, data = panggil("POST", "/chat-foto", data=form,
                         files={"foto": (berkas.name, isi, berkas.type or "image/jpeg")})
    if kode == 503:
        data = {"jawaban": "Fitur baca foto belum aktif karena kunci Gemini belum diatur oleh admin. "
                           "Sementara ini, ketik soalnya ya!", "status": "error"}
    elif kode != 200:
        data = {"jawaban": str(data.get("detail", "Maaf, foto belum bisa dibaca. Coba foto yang lebih terang ya!")),
                "status": "error"}
    ss.pesan.append({"peran": "assistant", "teks": data.get("jawaban", ""), "respons": data, "pertanyaan": teks})


def cb_petunjuk_lagi(pertanyaan: str, tingkat: int):
    kirim_chat(pertanyaan, tingkat=tingkat, tampilkan_pertanyaan=False)


def cb_kirim_saran(teks: str):
    kirim_chat(teks)


def cb_reset_chat():
    ss.pesan = []
    ss.id_sesi = uuid.uuid4().hex


# ============================================================================
# SIDEBAR
# ============================================================================

with st.sidebar:
    st.markdown("### 🦉 Pengaturan Belajar")
    st.selectbox("Kelas kamu", PILIHAN_KELAS, key="kelas")
    st.toggle("Mode latihan kuis", key="mode_kuis",
              help="Jika aktif, Defi tidak langsung memberi jawaban. Kamu akan dipandu dengan petunjuk dulu.")
    st.button("🧹 Mulai obrolan baru", on_click=cb_reset_chat, use_container_width=True)
    st.divider()
    st.markdown("#### ✏️ Rumus bertanya: **TANYA**")
    st.markdown(
        "- **T**ulis kata tanya (Apa, Bagaimana, Berapa)\n"
        "- **A**rahkan topiknya\n"
        "- **N**yatakan kelasmu\n"
        "- **Y**ang kamu bingungkan, sebutkan\n"
        "- **A**tur bantuan: *beri petunjuk dulu ya*"
    )
    st.caption("Defi hanya membahas pelajaran SD. Pertanyaan di luar pelajaran akan ditolak dengan ramah.")


st.markdown(
    """
    <div class="defi-hero">
      <h1>🦉 Halo, aku Defi!</h1>
      <p>Teman belajar PRISMA untuk siswa SD. Tanya pelajaran, unggah foto soal, atau latihan soal bersamaku.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

tab_chat, tab_latihan, tab_panduan = st.tabs(["💬 Tanya Defi", "📝 Latihan Soal", "💡 Cara Bertanya"])


# ============================================================================
# TAB 1: CHAT
# ============================================================================

with tab_chat:
    if not ss.pesan:
        st.markdown("**Coba tanya salah satu ini:**")
        kolom = st.columns(3)
        contoh = ["Apa itu fotosintesis?", "Bagaimana cara mencari ide pokok paragraf?", "Berapa hasil 125 + 37?"]
        for k, teks in zip(kolom, contoh):
            k.button(teks, on_click=cb_kirim_saran, args=(teks,), use_container_width=True, key=f"contoh_{teks}")

    indeks_terakhir = max((i for i, p in enumerate(ss.pesan) if p["peran"] == "assistant"), default=-1)

    for i, p in enumerate(ss.pesan):
        with st.chat_message(p["peran"], avatar="🧒" if p["peran"] == "user" else "🦉"):
            if p.get("gambar"):
                st.image(p["gambar"], width=260)
            st.markdown(p["teks"])

            if p["peran"] != "assistant":
                continue
            r = p.get("respons") or {}

            # Tips cara bertanya (jika siswa menyalin soal mentah / terlalu singkat)
            tips = r.get("panduan_prompt")
            if tips and tips.get("tips"):
                with st.expander("💡 Tips supaya Defi lebih paham pertanyaanmu"):
                    st.write(tips["tips"])
                    if tips.get("contoh_perbaikan"):
                        st.caption("Contoh pertanyaan yang lebih jelas:")
                        st.code(tips["contoh_perbaikan"], language=None)

            # Petunjuk bertahap (kunci jawaban ditahan)
            sc = r.get("scaffolding") or {}
            if sc.get("aktif"):
                st.caption(f"🧩 Petunjuk tingkat {sc.get('tingkat')} dari 3")
                if sc.get("jawaban_ditahan") and i == indeks_terakhir:
                    berikut = sc.get("tingkat_berikutnya", 2)
                    label = "📖 Lihat pembahasan lengkap" if berikut >= 3 else "💡 Beri petunjuk lagi"
                    st.button(label, key=f"petunjuk_{i}", on_click=cb_petunjuk_lagi, args=(p["pertanyaan"], berikut))

            # Pertanyaan ditolak: tawarkan contoh pertanyaan pelajaran
            if r.get("status") == "di_luar_konteks" and i == indeks_terakhir:
                saran = (r.get("metadata") or {}).get("saran_pertanyaan") or []
                if saran:
                    kol = st.columns(len(saran))
                    for j, (k, s) in enumerate(zip(kol, saran)):
                        k.button(s, key=f"saran_{i}_{j}", on_click=cb_kirim_saran, args=(s,), use_container_width=True)

    with st.expander("📷 Unggah foto soal atau catatan"):
        with st.form("form_foto", clear_on_submit=True):
            foto = st.file_uploader("Pilih foto (JPG, PNG, WEBP, maks. 10 MB)", type=["jpg", "jpeg", "png", "webp"])
            tanya_foto = st.text_input("Apa yang ingin kamu tanyakan tentang foto ini?",
                                       placeholder="Contoh: Bagaimana cara mengerjakan soal nomor 2?")
            if st.form_submit_button("Kirim foto ke Defi"):
                if foto is None:
                    st.warning("Pilih fotonya dulu ya.")
                else:
                    with st.spinner("Defi sedang membaca fotomu..."):
                        kirim_foto(foto, tanya_foto)
                    st.rerun()

    masukan = st.chat_input("Tulis pertanyaanmu di sini... (contoh: Bagaimana cara menghitung keliling persegi?)")
    if masukan:
        with st.spinner("Defi sedang berpikir..."):
            kirim_chat(masukan)
        st.rerun()


# ============================================================================
# TAB 2: LATIHAN SOAL (BANK SOAL + SCAFFOLDING)
# ============================================================================

def cb_cek_jawaban(nomor: int, kunci_widget: str):
    jawaban = ss.get(kunci_widget)
    if jawaban is None or str(jawaban).strip() == "":
        ss.umpan_balik[nomor] = {"status": "kosong", "jawaban": "Isi jawabanmu dulu ya."}
        return
    jawaban = str(jawaban).split(".")[0] if ss.kuis["soal_map"][nomor].get("pilihan") else str(jawaban)
    kode, data = panggil("POST", "/kuis/jawab", json={"id_kuis": ss.kuis["id_kuis"], "nomor": nomor, "jawaban": jawaban})
    if kode == 404:
        data = {"status": "error", "jawaban": "Latihan ini sudah kedaluwarsa. Buat soal baru ya."}
    ss.umpan_balik[nomor] = data
    if data.get("ringkasan"):
        ss.ringkasan = data["ringkasan"]


def cb_minta_petunjuk(nomor: int):
    kode, data = panggil("POST", "/kuis/petunjuk", json={"id_kuis": ss.kuis["id_kuis"], "nomor": nomor})
    ss.umpan_balik[nomor] = data if kode == 200 else {"status": "error", "jawaban": "Petunjuk belum bisa diambil."}


with tab_latihan:
    st.markdown("Buat soal latihan dari topik apa saja. Kalau jawabanmu belum tepat, Defi memberi **petunjuk dulu**, "
                "pembahasan baru muncul setelah kamu mencoba beberapa kali.")
    with st.form("form_bank_soal"):
        k1, k2 = st.columns([2, 1])
        topik = k1.text_input("Topik", placeholder="Contoh: perkalian, pecahan, fotosintesis, ide pokok")
        kelas_soal = k2.selectbox("Kelas", PILIHAN_KELAS[1:], index=2)
        k3, k4, k5 = st.columns(3)
        jumlah = k3.slider("Jumlah soal", 1, 10, 5)
        tipe_label = k4.selectbox("Bentuk soal", ["Pilihan ganda", "Isian", "Campuran"])
        tingkat_label = k5.selectbox("Tingkat", ["Mudah", "Sedang", "Sulit"], index=1)
        buat = st.form_submit_button("✨ Buat soal", type="primary")

    if buat:
        if not topik.strip():
            st.warning("Tulis topiknya dulu ya.")
        else:
            tipe = {"Pilihan ganda": "pilihan_ganda", "Isian": "isian", "Campuran": "campuran"}[tipe_label]
            with st.spinner("Defi sedang menyiapkan soal..."):
                kode, data = panggil("POST", "/bank-soal", json={
                    "topik": topik, "kelas": kelas_soal, "jumlah": jumlah, "tipe": tipe,
                    "tingkat": tingkat_label.lower()})
            if kode == 200 and data.get("status") == "success":
                ss.kuis = {"id_kuis": data["id_kuis"], "soal": data["soal"], "info": data["info"],
                           "soal_map": {s["nomor"]: s for s in data["soal"]}}
                ss.umpan_balik, ss.ringkasan = {}, None
            else:
                ss.kuis = None
                st.warning(data.get("jawaban") or data.get("detail") or "Soal belum bisa dibuat. Coba topik lain ya.")

    if ss.kuis:
        info = ss.kuis["info"]
        total = len(ss.kuis["soal"])
        benar = (ss.ringkasan or {}).get("benar", 0)
        selesai = (ss.ringkasan or {}).get("selesai", 0)
        st.subheader(f"Latihan: {info['topik']} ({info['kelas']})")
        st.progress(selesai / total if total else 0, text=f"Selesai {selesai} dari {total} soal | Benar: {benar}")

        for s in ss.kuis["soal"]:
            n = s["nomor"]
            fb = ss.umpan_balik.get(n, {})
            tuntas = fb.get("status") in ("benar", "dibahas", "sudah_selesai")
            with st.container(border=True):
                st.markdown(f"**Soal {n}.** {s['pertanyaan']}")
                kunci_widget = f"jawab_{ss.kuis['id_kuis']}_{n}"
                if s.get("pilihan"):
                    st.radio("Pilih jawaban:", [f"{h}. {t}" for h, t in s["pilihan"].items()],
                             index=None, key=kunci_widget, disabled=tuntas, label_visibility="collapsed")
                elif s.get("tipe") == "uraian":
                    st.text_area("Jawabanmu:", key=kunci_widget, disabled=tuntas, height=80)
                else:
                    st.text_input("Jawabanmu:", key=kunci_widget, disabled=tuntas)

                b1, b2, _ = st.columns([1.4, 1.2, 2])
                b1.button("✅ Cek jawaban", key=f"cek_{kunci_widget}", on_click=cb_cek_jawaban,
                          args=(n, kunci_widget), disabled=tuntas, use_container_width=True)
                b2.button("💡 Petunjuk", key=f"hint_{kunci_widget}", on_click=cb_minta_petunjuk,
                          args=(n,), disabled=tuntas, use_container_width=True)

                status = fb.get("status")
                if status == "benar":
                    st.success(fb["jawaban"])
                elif status == "coba_lagi":
                    st.warning(fb["jawaban"] + f"  \n*Sisa kesempatan sebelum pembahasan: {fb.get('sisa_kesempatan')}*")
                elif status in ("dibahas", "sudah_selesai"):
                    st.info(fb["jawaban"])
                elif status == "petunjuk":
                    st.info(fb["jawaban"])
                elif status in ("kosong", "error"):
                    st.warning(fb["jawaban"])

        if selesai == total and total:
            st.balloons()
            st.success(f"Hebat! Kamu menyelesaikan semua soal dengan {benar} jawaban benar dari {total} soal.")


# ============================================================================
# TAB 3: PANDUAN CARA BERTANYA
# ============================================================================

with tab_panduan:
    kode, panduan = panggil("GET", "/panduan-prompting")
    if kode == 200:
        st.subheader(panduan["judul"])
        st.write(panduan["ringkas"])
        kolom = st.columns(5)
        for k, item in zip(kolom, panduan["rumus_tanya"]):
            with k:
                st.markdown(f"<div class='tanya-huruf'>{item['huruf']}</div>", unsafe_allow_html=True)
                st.markdown(f"**{item['arti']}**")
                st.caption(item["contoh"])

        st.markdown("#### Tips")
        for t in panduan["tips"]:
            st.markdown(f"- {t}")

        st.markdown("#### Contoh")
        for c in panduan["contoh"]:
            a, b = st.columns(2)
            a.error(f"❌ Kurang tepat:\n\n{c['kurang_tepat']}")
            b.success(f"✅ Lebih tepat:\n\n{c['lebih_tepat']}")

    st.markdown("#### Cek pertanyaanmu sebelum dikirim")
    uji = st.text_area("Tulis pertanyaanmu:", placeholder="Tempel soal atau pertanyaanmu di sini")
    if st.button("Periksa pertanyaan"):
        kode, hasil = panggil("POST", "/cek-prompt", json={"pertanyaan": uji or ""})
        if kode == 200 and hasil.get("perlu_perbaikan"):
            st.warning(hasil["tips"])
            if hasil.get("contoh_perbaikan"):
                st.code(hasil["contoh_perbaikan"], language=None)
        elif kode == 200:
            st.success("Pertanyaanmu sudah jelas. Defi pasti lebih mudah membantumu!")
