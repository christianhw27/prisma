/**
 * PRISMA - Defi Web Engine (100% Native Web Port dari prisma-chatbot/main.py)
 * Memindahkan seluruh logika Python (Kalkulator Dinamis, Lemmatizer, TF-IDF Dataset, dan Gemini Vision)
 * langsung ke dalam lingkungan browser / web client tanpa perlu hosting server terpisah.
 */

// ── 1. API Key Gemini dari Konfigurasi Lingkungan (Environment Variables) ───
const DEFAULT_GEMINI_KEY = (typeof import.meta !== 'undefined' && import.meta.env ? import.meta.env.VITE_GEMINI_API_KEY : '') || ''
const GEMINI_MODEL = 'gemini-1.5-flash'

// ── 2. Persona Kak Defi untuk Gemini ──────────────────────────────────────
const DEFI_SYSTEM_PROMPT = `
Kamu adalah Kak Defi, teman belajar ceria dan pintar di PRISMA untuk siswa SD.
Tugas utamamu adalah menjawab pertanyaan konsep secara TEPAT, SINGKAT, dan JELAS, serta membimbing siswa saat bertanya tentang soal latihan/kuis.

Pedoman Wajib (Hemat Token):
1. Untuk pertanyaan konsep (misalnya "Apa itu fotosintesis?"), langsung ke inti jawaban dalam 2-3 kalimat sederhana.
2. Untuk soal cerita/kuis/latihan, JANGAN langsung membocorkan jawaban akhir (angka hasil akhir atau huruf pilihan) kecuali diminta di MODE PEMBAHASAN TINGKAT 3. Bantu siswa memahami langkah awalnya saja.
3. Akhiri dengan satu kalimat penyemangat singkat (misalnya: "Tetap semangat belajar ya!").
4. Hindari kata-kata rumit atau penjelasan bertele-tele. Maksimal panjang jawaban 50-70 kata.
5. JANGAN PERNAH memakai format LaTeX atau tanda dolar (seperti $...$, $$...$$, \\dots, \\times, \\div, \\frac). Gunakan teks biasa dan simbol matematika sederhana yang mudah dibaca anak SD (contoh: ×, ÷, +, -, =, ..., 1/2).
`

const DEFI_VISION_PROMPT = `
Kamu adalah Kak Defi, kakak pendamping belajar yang ramah dan ceria di PRISMA untuk siswa SD.
Tugas utamamu adalah MEMBACA dan MEMBIMBING foto soal atau catatan siswa.

Panduan penting (Singkat & Jelas):
1. Bacalah tulisan tangan atau teks cetak pada foto dengan teliti (OCR).
2. Tuliskan kembali secara singkat apa yang ditanyakan soal tersebut.
3. Ikuti aturan MODE PETUNJUK bila ada: JANGAN langsung menulis hasil akhir (= angka jawaban) atau pilihan yang benar kecuali MODE PEMBAHASAN TINGKAT 3 aktif.
4. Akhiri dengan satu kalimat penyemangat atau pertanyaan pancingan agar siswa mencoba sendiri.
5. JANGAN PERNAH memakai format LaTeX atau tanda dolar (seperti $...$, $$...$$, \\dots, \\times, \\div, \\frac). Gunakan teks biasa dan simbol matematika sederhana yang mudah dibaca anak SD (contoh: ×, ÷, +, -, =, ..., 1/2).
`

const DEFI_ANSWER_PROMPT = `
Kamu adalah Kak Defi, teman belajar ceria dan pintar di PRISMA untuk siswa SD.
Siswa sudah mencoba mengerjakan soal sebelumnya dan SEKARANG meminta jawaban lengkap beserta pembahasannya.

Panduan Wajib:
1. Bacalah soal (teks atau foto) dengan sangat teliti.
2. Jelaskan penyelesaian lengkap langkah demi langkah (step-by-step) dengan bahasa sederhana yang mudah dipahami anak SD.
3. WAJIB sebutkan jawaban akhirnya dengan jelas (contoh: "Jawaban Akhir: 1.219" atau "Jawaban yang benar: B").
4. JANGAN menahan jawaban dan JANGAN menggiring siswa dengan pertanyaan tebakan seperti "Berapa hasilnya ya?".
5. Akhiri dengan satu kalimat apresiasi singkat dan ajakan tetap semangat belajar.
6. JANGAN PERNAH memakai format LaTeX atau tanda dolar (seperti $...$, $$...$$, \\dots, \\times, \\div, \\frac). Gunakan teks biasa dan simbol matematika sederhana (×, ÷, +, -, =, ..., 1/2).
`

// ── 3. Kamus Lemma & Sinonim Bahasa Indonesia (dari main.py) ───────────────
export const INDO_LEMMA_MAP = {
  // Penjumlahan / Tambah
  "menjumlahkan": "jumlah",
  "penjumlahan": "jumlah",
  "menjumlah": "jumlah",
  "dijumlahkan": "jumlah",
  "dijumlah": "jumlah",
  "menambahkan": "tambah",
  "penambahan": "tambah",
  "ditambahkan": "tambah",
  "bertambah": "tambah",

  // Pengurangan / Kurang
  "mengurangkan": "kurang",
  "pengurangan": "kurang",
  "mengurang": "kurang",
  "dikurangkan": "kurang",
  "dikurang": "kurang",
  "berkurang": "kurang",

  // Perkalian / Kali
  "mengalikan": "kali",
  "perkalian": "kali",
  "dikalikan": "kali",
  "mengali": "kali",
  "dikali": "kali",
  "berkali": "kali",

  // Pembagian / Bagi
  "membagi": "bagi",
  "membagikan": "bagi",
  "pembagian": "bagi",
  "dibagikan": "bagi",
  "dibagi": "bagi",
  "terbagi": "bagi",

  // Menentukan / Tentu
  "menentukan": "tentu",
  "penentuan": "tentu",
  "ditentukan": "tentu",
  "tertentu": "tentu",

  // Menghitung / Hitung
  "menghitung": "hitung",
  "perhitungan": "hitung",
  "penghitungan": "hitung",
  "dihitung": "hitung",
  "berhitung": "hitung",

  // Membandingkan / Banding
  "membandingkan": "banding",
  "perbandingan": "banding",
  "dibandingkan": "banding",

  // Mengurutkan / Urut
  "mengurutkan": "urut",
  "pengurutan": "urut",
  "diurutkan": "urut",
  "berurutan": "urut",

  // Menyelesaikan / Selesai
  "menyelesaikan": "selesai",
  "penyelesaian": "selesai",
  "diselesaikan": "selesai",

  // Menemukan / Temu
  "menemukan": "temu",
  "penemuan": "temu",
  "ditemukan": "temu",

  // Mencari / Cari
  "mencari": "cari",
  "pencarian": "cari",
  "dicari": "cari",

  // Menyusun / Susun
  "menyusun": "susun",
  "penyusunan": "susun",
  "disusun": "susun",

  // Membedakan / Beda
  "membedakan": "beda",
  "perbedaan": "beda",
  "dibedakan": "beda",

  // Menjelaskan / Jelas
  "menjelaskan": "jelas",
  "penjelasan": "jelas",
  "dijelaskan": "jelas",

  // Mengukur / Ukur
  "mengukur": "ukur",
  "pengukuran": "ukur",
  "diukur": "ukur",

  // Membilang / Bilang
  "membilang": "bilang",
  "pembilangan": "bilang",
  "dibilang": "bilang",

  // Mengubah / Ubah
  "mengubah": "ubah",
  "perubahan": "ubah",
  "diubah": "ubah",

  // Menyederhanakan / Sederhana
  "menyederhanakan": "sederhana",
  "penyederhanaan": "sederhana",
  "disederhanakan": "sederhana",

  // Menggabungkan / Gabung
  "menggabungkan": "gabung",
  "penggabungan": "gabung",
  "digabungkan": "gabung",

  // Menulis / Tulis
  "menuliskan": "tulis",
  "menulis": "tulis",
  "penulisan": "tulis",
  "ditulis": "tulis",

  // Membaca / Baca
  "membaca": "baca",
  "bacaan": "baca",
  "pembacaan": "baca",
  "dibaca": "baca",

  // Menyimpulkan / Simpul
  "menyimpulkan": "simpul",
  "kesimpulan": "simpul",
  "penyimpulan": "simpul",
  "disimpulkan": "simpul"
}

export const SYNONYMS = {
  "jumlah": ["tambah", "total", "gabung"],
  "tambah": ["jumlah", "total", "gabung"],
  "kurang": ["selisih"],
  "selisih": ["kurang"],
  "kali": ["lipat", "ganda"],
  "lipat": ["kali", "ganda"],
  "bagi": ["distribusi", "pecah"],
  "hitung": ["operasi", "kalkulasi"],
  "arti": ["definisi", "pengertian", "maksud", "makna"],
  "definisi": ["arti", "pengertian", "maksud"],
  "pengertian": ["arti", "definisi", "maksud"],
  "makna": ["arti", "maksud", "pengertian"],
  "cara": ["langkah", "tahap", "metode"],
  "langkah": ["cara", "tahap", "metode"],
  "ciri": ["karakteristik", "sifat", "tanda"],
  "contoh": ["misal", "ilustrasi", "sampel"],
  "fungsi": ["kegunaan", "manfaat", "tujuan"],
  "manfaat": ["fungsi", "kegunaan", "faedah"],
  "tujuan": ["fungsi", "maksud", "arah"]
}

export const INDO_STOPWORDS = new Set([
  "yang", "dan", "di", "ke", "dari", "adalah", "untuk",
  "dengan", "pada", "dalam", "sebuah", "suatu", "oleh",
  "juga", "atau", "sebagai", "dapat", "bisa", "akan",
  "telah", "sudah", "ini", "itu", "tersebut", "tentang",
  "secara", "karena", "sehingga", "maka", "tetapi",
  "namun", "hanya", "para", "setiap", "semua", "banyak",
  "beberapa", "lain", "lainnya", "harus", "perlu", "wajib",
  "sangat", "lebih", "paling", "terhadap", "kepada",
  "antar", "antara", "saat", "ketika", "waktu", "bila",
  "jika", "kalau", "agar", "supaya", "meskipun", "walaupun"
])

// ── 4. Formatter & Pembersih Teks Ramah Anak ──────────────────────────────
function stripLatex(text) {
  if (!text || (!text.includes('$') && !text.includes('\\'))) return text

  let s = text
    // Pembatas blok / inline LaTeX
    .replace(/\$\$([\s\S]+?)\$\$/g, '$1')
    .replace(/\\\[([\s\S]+?)\\\]/g, '$1')
    .replace(/\\\(([\s\S]+?)\\\)/g, '$1')
    // Perintah LaTeX umum -> simbol Unicode ramah anak SD
    .replace(/\\(?:d|t)?frac\{([^{}]+)\}\{([^{}]+)\}/g, '$1/$2')
    .replace(/\\sqrt\{([^{}]+)\}/g, '√$1')
    .replace(/\\(?:text|mathrm|mathbf|textbf|mathit|textit|operatorname)\{([^{}]*)\}/g, '$1')
    .replace(/\\(?:l|c|v|d)?dots\b/g, '...')
    .replace(/\\times\b/g, '×')
    .replace(/\\div\b/g, '÷')
    .replace(/\\cdot\b/g, '×')
    .replace(/\\pm\b/g, '±')
    .replace(/\\neq?\b/g, '≠')
    .replace(/\\leq?\b/g, '≤')
    .replace(/\\geq?\b/g, '≥')
    .replace(/\\approx\b/g, '≈')
    .replace(/\\(?:rightarrow|to)\b/g, '→')
    .replace(/\\Rightarrow\b/g, '⇒')
    .replace(/\\leftarrow\b/g, '←')
    .replace(/\\pi\b/g, 'π')
    .replace(/\^\{\\circ\}|\^\\circ|\\degree\b/g, '°')
    .replace(/\^\{2\}|\^2\b/g, '²')
    .replace(/\^\{3\}|\^3\b/g, '³')
    .replace(/\\(?:left|right)\b/g, '')
    .replace(/\\(?:quad|qquad)\b/g, ' ')
    .replace(/\\([,;! ])/g, ' ')
    .replace(/\\%/g, '%')
    // Hapus tanda dolar inline math ($6, 12, 18, ...$)
    .replace(/\$([^$\n]+?)\$/g, '$1')
    // Rapikan spasi sebelum "..." jika muncul dari "30, ..." atau "30,..."
    .replace(/,\s*\.\.\./g, ', ...')
    // Hapus sisa backslash perintah LaTeX yang tidak dikenal
    .replace(/\\[a-zA-Z]+/g, '')

  return s
}

export function cleanJawaban(text) {
  if (!text) return ''
  let cleaned = stripLatex(text)
    .replace(/\r\n/g, '\n')
    .replace(/\r/g, '\n')
    .replace(/[""]/g, "'")
    .replace(/\s\?\s(?=[0-9a-zA-Z/]+)/g, ' ➔ ')
    .replace(/[ \t]+/g, ' ')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
  return cleaned
}

function formatNum(val) {
  if (Number.isInteger(val)) return String(val)
  return val.toFixed(2).replace(/\.?0+$/, '').replace('.', ',')
}

// ── 5. Ekstraktor Benda / Satuan (dari main.py) ────────────────────────────
const DAFTAR_BENDA = [
  "buah apel", "butir telur", "butir kelereng", "buah mangga", "buah jeruk",
  "buah kue", "bungkus permen", "buah bola", "batang pensil", "lembar kertas",
  "buah buku", "potong kue", "ekor ikan", "ekor ayam", "ekor burung",
  "apel", "telur", "kelereng", "mangga", "jeruk", "kue", "permen", "bola",
  "pensil", "buku", "penghapus", "penggaris", "biskuit", "roti", "donat",
  "bunga", "balon", "gelas", "piring", "kursi", "meja", "kucing", "ayam",
  "ikan", "kelinci", "anak", "orang", "siswa", "murid", "lembar", "butir",
  "buah", "ekor", "potong", "kotak", "bungkus", "batang", "helai", "tas",
  "rupiah", "meter", "sentimeter", "liter", "gram", "kilogram", "cm", "kg"
]

function extractBenda(query) {
  const qLower = query.toLowerCase()
  for (const benda of DAFTAR_BENDA) {
    const pattern = new RegExp(`\\b${benda}\\b`, 'i')
    if (pattern.test(qLower)) {
      return benda
    }
  }
  return null
}

// ── 6. Mesin Penjelas Matematika Dinamis Super Ramah Anak ─────────────────
function explainAddition(a, b, benda = null) {
  const res = a + b
  const namaBenda = benda || "buah apel"
  const satuanLabel = benda ? ` ${benda}` : ""

  if (Number.isInteger(a) && Number.isInteger(b) && a >= 0 && b >= 0 && a <= 10 && b <= 10) {
    const ia = Math.round(a), ib = Math.round(b), ir = Math.round(res)
    return cleanJawaban(
      `Halo sahabat pintar! Yuk, kita selesaikan penjumlahan **${ia} + ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
      `1. Bayangkan kamu memiliki **${ia} ${namaBenda}** di keranjangmu.\n` +
      `2. Lalu temanmu menambahkan lagi **${ib} ${namaBenda}** ke dalam keranjang.\n` +
      `3. Sekarang kita hitung maju sebanyak **${ib}** langkah dari **${ia}**: hasilnya adalah **${ir} ${namaBenda}**!\n\n` +
      `🎉 **Kesimpulan:**\n` +
      `Jadi, **${ia}${satuanLabel} + ${ib}${satuanLabel} = ${ir}${satuanLabel}**.\n\n` +
      `Pintar sekali! Menghitung bersama Kak Defi itu seru dan mudah kan? Semangat terus ya! 🚀`
    )
  }

  if (Number.isInteger(a) && Number.isInteger(b) && a >= 0 && b >= 0) {
    const ia = Math.round(a), ib = Math.round(b), ir = Math.round(res)
    const satuanA = ia % 10, satuanB = ib % 10
    const puluhanA = Math.floor(ia / 10), puluhanB = Math.floor(ib / 10)
    const sumSatuan = satuanA + satuanB
    const sumPuluhan = puluhanA + puluhanB

    let steps = [
      `1. Uraikan kedua bilangan sesuai nilai tempatnya:\n` +
      `   • **${ia}** = **${puluhanA} puluhan** + **${satuanA} satuan**.\n` +
      `   • **${ib}** = **${puluhanB} puluhan** + **${satuanB} satuan**.\n`,
      `2. Jumlahkan angka satuannya terlebih dahulu:\n` +
      `   • **${satuanA} + ${satuanB} = ${sumSatuan}**.`
    ]

    if (sumSatuan >= 10) {
      const simpan = Math.floor(sumSatuan / 10)
      const sisaSatuan = sumSatuan % 10
      steps.push(
        `3. Karena hasil satuan adalah **${sumSatuan}** (lebih dari 9), kita tulis satuannya **${sisaSatuan}** dan simpan **${simpan} puluhan** ke depan.\n` +
        `4. Jumlahkan angka puluhannya beserta angka simpanan:\n` +
        `   • **${puluhanA} + ${puluhanB} + ${simpan} (simpanan) = ${sumPuluhan + simpan} puluhan**.\n` +
        `5. Gabungkan hasil puluhan dan satuannya sehingga diperoleh: **${ir}${satuanLabel}**.`
      )
    } else {
      steps.push(
        `3. Jumlahkan angka puluhannya:\n` +
        `   • **${puluhanA} + ${puluhanB} = ${sumPuluhan} puluhan**.\n` +
        `4. Gabungkan hasil puluhan dan satuannya sehingga diperoleh: **${ir}${satuanLabel}**.`
      )
    }

    return cleanJawaban(
      `Halo sahabat pintar! Yuk, kita selesaikan penjumlahan **${ia} + ${ib}${satuanLabel}** dengan cara bersusun bersama Kak Defi! 🌟\n\n` +
      steps.join('\n\n') + '\n\n' +
      `🎉 **Kesimpulan:**\n` +
      `Jadi, **${ia}${satuanLabel} + ${ib}${satuanLabel} = ${ir}${satuanLabel}**.\n\n` +
      `Hebat sekali! Penjumlahan langkah demi langkah membuat perhitunganmu selalu teliti dan benar! Tetap semangat ya! 🚀`
    )
  }

  return cleanJawaban(
    `Halo sahabat pintar! Hasil penjumlahan dari **${formatNum(a)} + ${formatNum(b)}${satuanLabel}** adalah **${formatNum(res)}${satuanLabel}**.\n\nLuar biasa, kamu sangat teliti dalam berhitung! Teruslah rajin belajar ya! 🚀`
  )
}

function explainSubtraction(a, b, benda = null) {
  const res = a - b
  const namaBenda = benda || "kelereng"
  const satuanLabel = benda ? ` ${benda}` : ""

  if (a < b) {
    return cleanJawaban(
      `Halo sahabat pintar! Yuk, kita lihat pengurangan **${formatNum(a)} - ${formatNum(b)}${satuanLabel}** bersama Kak Defi: 🌟\n\n` +
      `💡 Karena angka **${formatNum(a)}** lebih kecil daripada **${formatNum(b)}**, jika dikurangkan hasilnya adalah bilangan negatif yaitu **${formatNum(res)}${satuanLabel}**.\n\n` +
      `📌 Di sekolah dasar, kita biasanya mengurangkan bilangan yang lebih besar dengan yang lebih kecil ya: **${formatNum(b)} - ${formatNum(a)} = ${formatNum(b - a)}${satuanLabel}**.\n\n` +
      `Tetap semangat belajar ya, kamu pasti bisa! 🚀`
    )
  }

  // 1. Bilangan kecil sederhana (a <= 10 dan b <= 10)
  if (Number.isInteger(a) && Number.isInteger(b) && a <= 10 && b <= 10) {
    const ia = Math.round(a), ib = Math.round(b), ir = Math.round(res)
    return cleanJawaban(
      `Halo sahabat pintar! Yuk, kita selesaikan pengurangan **${ia} - ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
      `1. Bayangkan kamu memiliki **${ia} ${namaBenda}** yang manis.\n` +
      `2. Lalu sebanyak **${ib} ${namaBenda}** kamu berikan kepada temanmu.\n` +
      `3. Sekarang kita hitung mundur sebanyak **${ib}** langkah dari **${ia}**: sisanya adalah **${ir} ${namaBenda}**!\n\n` +
      `🎉 **Kesimpulan:**\n` +
      `Jadi, **${ia}${satuanLabel} - ${ib}${satuanLabel} = ${ir}${satuanLabel}**.\n\n` +
      `Pintar sekali! Menghitung dengan membayangkan benda nyata membuat belajar jadi seru dan mudah! Semangat terus ya! 🚀`
    )
  }

  // 2. Bilangan khusus: Kelipatan 100 (misal 100 - 5, 100 - 25, 200 - 45)
  if (Number.isInteger(a) && Number.isInteger(b) && a >= 100 && a % 100 === 0 && b < 100) {
    const ia = Math.round(a), ib = Math.round(b), ir = Math.round(res)
    const sisaRatusan = ia - 100
    if (sisaRatusan === 0) {
      // Kasus 100 - b (seperti soal 100 - 5)
      return cleanJawaban(
        `Halo sahabat pintar! Yuk, kita selesaikan pengurangan **100 - ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
        `💡 **Cara Cepat & Mudah Memahami:**\n\n` +
        `1. Uraikan angka **100** menjadi **90 + 10**.\n` +
        `2. Kurangkan bagian satuannya terlebih dahulu: **10 - ${ib} = ${10 - ib}**.\n` +
        `3. Gabungkan kembali dengan sisa puluhannya: **90 + ${10 - ib} = ${ir}${satuanLabel}**.\n\n` +
        `✨ **Trik Hitung Mundur:**\n` +
        `Jika kamu hitung mundur ${ib} langkah dari 100, kamu akan tepat sampai di angka **${ir}**!\n\n` +
        `🎉 **Kesimpulan:**\n` +
        `Jadi, **100 - ${ib}${satuanLabel} = ${ir}${satuanLabel}**.\n\n` +
        `Hebat sekali! Pengurangan bilangan ratusan ternyata sangat mudah kan? Tetap semangat belajar ya! 🚀`
      )
    } else {
      return cleanJawaban(
        `Halo sahabat pintar! Yuk, kita selesaikan pengurangan **${ia} - ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
        `1. Uraikan bilangan **${ia}** menjadi **${sisaRatusan} + 100**.\n` +
        `2. Kurangkan bagian 100 dengan **${ib}**: **100 - ${ib} = ${100 - ib}**.\n` +
        `3. Jumlahkan kembali dengan bagian ratusannya: **${sisaRatusan} + ${100 - ib} = ${ir}${satuanLabel}**.\n\n` +
        `🎉 **Kesimpulan:**\n` +
        `Jadi, **${ia}${satuanLabel} - ${ib}${satuanLabel} = ${ir}${satuanLabel}**.\n\n` +
        `Luar biasa! Kamu sangat teliti dalam berhitung! Teruslah rajin berlatih ya! 🚀`
      )
    }
  }

  // 3. Bilangan 2-digit (11 s.d. 99) menggunakan nilai tempat bersusun
  if (Number.isInteger(a) && Number.isInteger(b) && a < 100 && b < 100) {
    const ia = Math.round(a), ib = Math.round(b), ir = Math.round(res)
    const satuanA = ia % 10, satuanB = ib % 10
    const puluhanA = Math.floor(ia / 10), puluhanB = Math.floor(ib / 10)

    let steps = [
      `1. Uraikan bilangan berdasarkan nilai tempatnya:\n` +
      `   • **${ia}** = **${puluhanA} puluhan** (nilainya ${puluhanA * 10}) + **${satuanA} satuan**.\n` +
      `   • **${ib}** = **${puluhanB} puluhan** (nilainya ${puluhanB * 10}) + **${satuanB} satuan**.`
    ]

    if (satuanA >= satuanB) {
      steps.push(
        `2. Kurangkan angka satuannya:\n` +
        `   • **${satuanA} satuan - ${satuanB} satuan = ${satuanA - satuanB} satuan**.`
      )
      if (puluhanA > 0 || puluhanB > 0) {
        steps.push(
          `3. Kurangkan angka puluhannya:\n` +
          `   • **${puluhanA} puluhan - ${puluhanB} puluhan = ${puluhanA - puluhanB} puluhan** (nilainya ${(puluhanA - puluhanB) * 10}).`
        )
      }
      steps.push(
        `4. Gabungkan hasil puluhan dan satuannya:\n` +
        `   • **${(puluhanA - puluhanB) * 10} + ${satuanA - satuanB} = ${ir}${satuanLabel}**.`
      )
    } else {
      steps.push(
        `2. Karena satuan **${satuanA}** lebih kecil dari **${satuanB}**, kita pinjam **1 puluhan** (nilainya 10) dari angka depan:\n` +
        `   • Satuan menjadi: **${satuanA} + 10 = ${satuanA + 10}**.\n` +
        `   • Puluhan tersisa: **${puluhanA} - 1 = ${puluhanA - 1} puluhan**.`
      )
      steps.push(
        `3. Kurangkan angka satuannya:\n` +
        `   • **${satuanA + 10} satuan - ${satuanB} satuan = ${satuanA + 10 - satuanB} satuan**.`
      )
      if (puluhanA - 1 > 0 || puluhanB > 0) {
        steps.push(
          `4. Kurangkan angka puluhannya:\n` +
          `   • **${puluhanA - 1} puluhan - ${puluhanB} puluhan = ${puluhanA - 1 - puluhanB} puluhan** (nilainya ${(puluhanA - 1 - puluhanB) * 10}).`
        )
      }
      steps.push(
        `5. Gabungkan hasil akhir:\n` +
        `   • Diperoleh hasil: **${ir}${satuanLabel}**.`
      )
    }

    return cleanJawaban(
      `Halo sahabat pintar! Yuk, kita selesaikan pengurangan **${ia} - ${ib}${satuanLabel}** dengan cara bersusun bersama Kak Defi! 🌟\n\n` +
      steps.join('\n\n') + '\n\n' +
      `🎉 **Kesimpulan:**\n` +
      `Jadi, **${ia}${satuanLabel} - ${ib}${satuanLabel} = ${ir}${satuanLabel}**.\n\n` +
      `Hebat sekali! Pengurangan dengan cara bersusun membuat hitunganmu rapi dan tepat! Semangat terus ya! 🚀`
    )
  }

  // 4. Umum untuk bilangan lainnya
  return cleanJawaban(
    `Halo sahabat pintar! Yuk, kita selesaikan pengurangan **${formatNum(a)} - ${formatNum(b)}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
    `1. Kurangkan kedua bilangan secara bertahap dari nilai tempat satuan, puluhan, hingga ratusan.\n` +
    `2. Hasil pengurangan yang didapat adalah **${formatNum(res)}${satuanLabel}**.\n\n` +
    `🎉 **Kesimpulan:**\n` +
    `Jadi, **${formatNum(a)}${satuanLabel} - ${formatNum(b)}${satuanLabel} = ${formatNum(res)}${satuanLabel}**.\n\n` +
    `Luar biasa! Teruslah rajin berlatih berhitung matematika ya! 🚀`
  )
}

function explainMultiplication(a, b, benda = null) {
  const res = a * b
  const satuanLabel = benda ? ` ${benda}` : ""
  const namaBenda = benda || "benda"

  if (Number.isInteger(a) && Number.isInteger(b) && a >= 0 && b >= 0) {
    const ia = Math.round(a), ib = Math.round(b), ir = Math.round(res)

    // Kasus perkalian dengan angka 0
    if (ia === 0 || ib === 0) {
      return cleanJawaban(
        `Halo sahabat pintar! Yuk, kita pelajari sifat perkalian **${ia} x ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
        `💡 **Aturan Emas Angka 0:**\n` +
        `Setiap bilangan jika dikalikan dengan angka **0**, hasilnya akan selalu **0**!\n\n` +
        `🎉 **Kesimpulan:**\n` +
        `Jadi, **${ia} x ${ib}${satuanLabel} = 0**.\n\n` +
        `Keren banget! Kamu sudah tahu salah satu rahasia matematika paling seru! Semangat terus ya! 🚀`
      )
    }

    // Kasus perkalian dengan angka 1
    if (ia === 1 || ib === 1) {
      const nonOne = ia === 1 ? ib : ia
      return cleanJawaban(
        `Halo sahabat pintar! Yuk, kita selesaikan perkalian **${ia} x ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
        `💡 **Aturan Bilangan 1:**\n` +
        `Setiap bilangan jika dikalikan dengan angka **1**, hasilnya adalah bilangan itu sendiri!\n\n` +
        `🎉 **Kesimpulan:**\n` +
        `Jadi, **${ia} x ${ib}${satuanLabel} = ${nonOne}${satuanLabel}**.\n\n` +
        `Pintar sekali! Sangat cepat dan tepat! Semangat belajarnya ya! 🚀`
      )
    }

    // Kasus perkalian bilangan 10 (seperti 10 x 10, 5 x 10, dll)
    if (ia === 10 || ib === 10) {
      return cleanJawaban(
        `Halo sahabat pintar! Yuk, kita selesaikan perkalian **${ia} x ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
        `💡 **Trik Ajaib Perkalian 10:**\n` +
        `Perkalian dengan angka 10 itu sangat mudah dan seru! Cukup ambil angka pasangannya, lalu tambahkan angka **0** di belakangnya!\n\n` +
        `1. Konsep dasar: **${ia} x ${ib}** artinya menjumlahkan puluhan sebanyak **${ia} kali**.\n` +
        `2. Jika kita hitung melompat kelipatan 10: ` +
        (ia <= 10 ? Array.from({length: ia}, (_, i) => (i + 1) * ib).join(', ') : `${ib}, ${ib*2}, ... , ${ir}`) + `.\n` +
        `3. Hasil akhirnya adalah **${ir}${satuanLabel}**!\n\n` +
        `🎉 **Kesimpulan:**\n` +
        `Jadi, **${ia} x ${ib}${satuanLabel} = ${ir}${satuanLabel}**.\n\n` +
        `Hebat sekali! Trik perkalian 10 membuat hitunganmu super kilat dan tepat! Tetap semangat ya! 🚀`
      )
    }

    // Kasus perkalian kecil (ia <= 6) -> cocok untuk penjumlahan berulang
    if (ia <= 6) {
      const addTerms = Array(ia).fill(`${ib}${satuanLabel}`).join(' + ')
      return cleanJawaban(
        `Halo sahabat pintar! Yuk, kita selesaikan perkalian **${ia} x ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
        `💡 **Konsep Perkalian (Penjumlahan Berulang):**\n` +
        `Perkalian **${ia} x ${ib}** artinya angka **${ib}${satuanLabel}** dijumlahkan sebanyak **${ia} kali**.\n\n` +
        `1. Bentuk penjumlahan berulang:\n` +
        `   • **${addTerms}**\n` +
        `2. Hitung hasil penjumlahannya:\n` +
        `   • Diperoleh hasil: **${ir}${satuanLabel}**\n\n` +
        `🎉 **Kesimpulan:**\n` +
        `Jadi, **${ia} x ${ib}${satuanLabel} = ${ir}${satuanLabel}**.\n\n` +
        `Keren banget! Kamu sudah paham konsep perkalian dengan sangat baik! Tetap semangat belajar ya! 🚀`
      )
    }

    // Kasus perkalian tabel 7, 8, 9, atau bilangan 2-digit bersusun
    if (ia <= 10 && ib <= 10) {
      return cleanJawaban(
        `Halo sahabat pintar! Yuk, kita selesaikan perkalian **${ia} x ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
        `💡 **Cara Mudah Mengingat Perkalian:**\n` +
        `1. Kita bisa pecah menjadi penjumlahan yang lebih mudah:\n` +
        `   • **5 x ${ib} = ${5 * ib}**\n` +
        `   • Sisanya: **${ia - 5} x ${ib} = ${(ia - 5) * ib}**\n` +
        `2. Sekarang kita jumlahkan keduanya:\n` +
        `   • **${5 * ib} + ${(ia - 5) * ib} = ${ir}${satuanLabel}**!\n\n` +
        `🎉 **Kesimpulan:**\n` +
        `Jadi, hasil dari **${ia} x ${ib}${satuanLabel} = ${ir}${satuanLabel}**.\n\n` +
        `Luar biasa! Strategi memecah perkalian membuat ingatanmu makin kuat! Semangat terus ya! 🚀`
      )
    }

    // Kasus perkalian bersusun untuk angka lebih besar (> 10)
    const bawah = Math.min(ia, ib), atas = Math.max(ia, ib)
    const satuanAtas = atas % 10
    const puluhanAtas = Math.floor(atas / 10) % 10
    const k1 = bawah * satuanAtas
    const tulisK1 = k1 % 10
    const simpanK1 = Math.floor(k1 / 10)

    return cleanJawaban(
      `Halo sahabat pintar! Yuk, kita selesaikan perkalian **${ia} x ${ib}${satuanLabel}** dengan cara bersusun bersama Kak Defi! 🌟\n\n` +
      `Kita susun dengan angka yang lebih besar di atas (**${atas}**) dan pengali di bawah (**${bawah}**):\n\n` +
      `1. Kalikan pengali (**${bawah}**) dengan satuan (**${satuanAtas}**):\n` +
      `   • **${bawah} x ${satuanAtas} = ${k1}** (Tulis **${tulisK1}**, simpan **${simpanK1}**).\n` +
      `2. Kalikan pengali (**${bawah}**) dengan puluhan (**${puluhanAtas}**):\n` +
      `   • **${bawah} x ${puluhanAtas} = ${bawah * puluhanAtas}**.\n` +
      `   • Tambahkan simpanan (${simpanK1}): **${bawah * puluhanAtas} + ${simpanK1} = ${bawah * puluhanAtas + simpanK1}**.\n` +
      `3. Gabungkan seluruh angka sehingga diperoleh hasil akhir: **${ir}${satuanLabel}**.\n\n` +
      `🎉 **Kesimpulan:**\n` +
      `Jadi, hasil dari **${ia} x ${ib}${satuanLabel} = ${ir}${satuanLabel}**.\n\n` +
      `Luar biasa! Kamu hebat bisa mengikuti perkalian bersusun dengan sangat teliti! Semangat terus ya! 🚀`
    )
  }

  return cleanJawaban(
    `Halo sahabat pintar! Hasil perkalian dari **${formatNum(a)} x ${formatNum(b)}${satuanLabel}** adalah **${formatNum(res)}${satuanLabel}**.\n\nHebat sekali, teruslah rajin berlatih matematika bersama Kak Defi ya! 🚀`
  )
}

function explainDivision(a, b, benda = null) {
  if (b === 0) {
    return cleanJawaban(
      `Wah, dalam matematika kita tidak bisa membagi sebuah bilangan dengan angka **0** ya sahabat pintar! 🛑\n\nCoba ganti angka pembaginya dengan angka lain selain 0 ya, Kak Defi siap bantu hitung! Tetap semangat! ✨`
    )
  }

  const res = a / b
  const satuanLabel = benda ? ` ${benda}` : ""
  const namaBenda = benda || "buah kue"

  if (Number.isInteger(a) && Number.isInteger(b) && a >= 0 && b > 0) {
    const ia = Math.round(a), ib = Math.round(b)
    const quotient = Math.floor(ia / ib)
    const remainder = ia % ib

    if (remainder === 0) {
      return cleanJawaban(
        `Halo sahabat pintar! Yuk, kita selesaikan pembagian **${ia} : ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
        `💡 **Konsep Pembagian (Membagi Sama Rata):**\n` +
        `Bayangkan kamu memiliki **${ia} ${namaBenda}** yang ingin dibagikan secara adil kepada **${ib} teman**.\n\n` +
        `1. Kita bagi **${ia} ${namaBenda}** ke dalam **${ib} kelompok** secara sama rata.\n` +
        `2. Setiap kelompok mendapatkan tepat **${quotient} ${namaBenda}**.\n` +
        `3. Karena **${ib} x ${quotient} = ${ia}**, maka semua ${namaBenda} terbagi habis tanpa sisa (sisa 0).\n\n` +
        `🎉 **Kesimpulan:**\n` +
        `Jadi, **${ia} : ${ib}${satuanLabel} = ${quotient}${satuanLabel}**.\n\n` +
        `Pintar sekali! Langkah-langkahmu sangat tepat dan rapi! Tetap semangat belajar ya! 🚀`
      )
    } else {
      const desimalStr = formatNum(res)
      return cleanJawaban(
        `Halo sahabat pintar! Yuk, kita selesaikan pembagian **${ia} : ${ib}${satuanLabel}** bersama Kak Defi! 🌟\n\n` +
        `💡 **Konsep Pembagian Bersisa:**\n` +
        `Bayangkan kita membagikan **${ia} ${namaBenda}** secara adil kepada **${ib} teman**.\n\n` +
        `1. Setiap teman mendapatkan **${quotient} ${namaBenda}** secara utuh (**${ib} x ${quotient} = ${ib * quotient}**).\n` +
        `2. Sisa ${namaBenda} yang belum terbagikan adalah: **${ia} - ${ib * quotient} = ${remainder} ${namaBenda}**.\n` +
        `3. Hasil pembagian: **${quotient} sisa ${remainder}${satuanLabel}** (atau bentuk desimal = **${desimalStr}${satuanLabel}**).\n\n` +
        `🎉 **Kesimpulan:**\n` +
        `Jadi, **${ia} dibagi ${ib}** hasilnya adalah **${quotient} sisa ${remainder}${satuanLabel}**.\n\n` +
        `Hebat sekali! Kamu sudah mengerti pembagian bersisa dengan sangat baik! Tetap semangat ya! 🚀`
      )
    }
  }

  return cleanJawaban(
    `Halo sahabat pintar! Hasil pembagian dari **${formatNum(a)} : ${formatNum(b)}${satuanLabel}** adalah **${formatNum(res)}${satuanLabel}**.\n\nPintar sekali, belajar berhitung bersama Kak Defi selalu menyenangkan! 🚀`
  )
}

// ── 7. Parser Matematika Dinamis (Port solve_dynamic_math) ────────────────
export function solveDynamicMath(query, kelas = null) {
  if (!query) return null
  const raw = query.toLowerCase().replace(/[?!]+$/, '').trim()

  const numbers = raw.match(/\d+(?:[.,]\d+)?/g)
  if (!numbers || numbers.length < 2) return null

  const n1Str = numbers[0]
  const n2Str = numbers[1]

  let opKey = null
  if (/(\d+\s*[:/÷]\s*\d+|\b(?:bagi|dibagi|membagi|bagikan|pembagian)\b)/.test(raw)) {
    opKey = 'div'
  } else if (/(\*|×|\d+\s*[xX]\s*\d+|\b(?:kali|dikali|mengalikan|kalikan|perkalian)\b)/.test(raw)) {
    opKey = 'mul'
  } else if (/(\d+\s*-\s*\d+|\b(?:kurang|dikurang|mengurangkan|kurangkan|pengurangan|selisih)\b)/.test(raw)) {
    opKey = 'sub'
  } else if (/(\+|\b(?:tambah|ditambah|menjumlahkan|jumlahkan|dijumlahkan|penjumlahan|jumlah|gabung|gabungkan)\b)/.test(raw)) {
    opKey = 'add'
  }

  if (!opKey) return null

  const a = parseFloat(n1Str.replace(',', '.'))
  const b = parseFloat(n2Str.replace(',', '.'))
  if (isNaN(a) || isNaN(b)) return null

  const benda = extractBenda(query)
  let jawaban = ''
  let opLabel = ''

  if (opKey === 'add') {
    jawaban = explainAddition(a, b, benda)
    opLabel = `Penjumlahan (${n1Str} dan ${n2Str})`
  } else if (opKey === 'sub') {
    jawaban = explainSubtraction(a, b, benda)
    opLabel = `Pengurangan (${n1Str} dan ${n2Str})`
  } else if (opKey === 'mul') {
    jawaban = explainMultiplication(a, b, benda)
    opLabel = `Perkalian (${n1Str} dan ${n2Str})`
  } else if (opKey === 'div') {
    jawaban = explainDivision(a, b, benda)
    opLabel = `Pembagian (${n1Str} dan ${n2Str})`
  }

  return {
    sumber: 'kalkulator_matematika',
    status: 'success',
    confidence: 1.0,
    jawaban,
    metadata: {
      id_data: 'MATH_DYNAMIC',
      kelas: kelas || 'Semua Kelas',
      kategori: 'numerasi',
      topik: opLabel,
      capaian_pembelajaran: 'Menghitung matematika dinamis langkah demi langkah'
    }
  }
}

// ── 8. Pencarian Cerdas Dataset PRISMA (Ketat & Bebas Salah Tebak) ──────────
const GENERIC_QUERY_WORDS = new Set([
  'cara', 'buat', 'membuat', 'bikin', 'arti', 'maksud', 'jelaskan', 'pengertian',
  'contoh', 'apa', 'siapa', 'kapan', 'dimana', 'bagaimana', 'mengapa', 'kenapa',
  'berapa', 'apakah', 'ada', 'bisa', 'tahu', 'kak', 'defi', 'tanya', 'tolong',
  'tentang', 'isi'
])

const STRUCTURAL_WORDS = new Set([
  'kelas', 'bab', 'materi', 'pelajaran', 'kurikulum', 'soal', 'kuis'
])

const KELAS_MAP = {
  '1': 1, 'satu': 1, 'i': 1,
  '2': 2, 'dua': 2, 'ii': 2,
  '3': 3, 'tiga': 3, 'iii': 3,
  '4': 4, 'empat': 4, 'iv': 4,
  '5': 5, 'lima': 5, 'v': 5,
  '6': 6, 'enam': 6, 'vi': 6
}

const BAB_MAP = {
  '1': 1, 'satu': 1, 'i': 1,
  '2': 2, 'dua': 2, 'ii': 2,
  '3': 3, 'tiga': 3, 'iii': 3,
  '4': 4, 'empat': 4, 'iv': 4,
  '5': 5, 'lima': 5, 'v': 5,
  '6': 6, 'enam': 6, 'vi': 6,
  '7': 7, 'tujuh': 7, 'vii': 7,
  '8': 8, 'delapan': 8, 'viii': 8
}

let datasetCache = null
let chapterIndexCache = null

export async function getClientDataset() {
  if (datasetCache && datasetCache.length) return datasetCache
  try {
    const res = await fetch('/chatbot-dataset.json?v=20261213')
    if (res.ok) {
      datasetCache = await res.json()
    }
  } catch (e) {
    console.warn('[Defi Web Engine] Gagal memuat chatbot-dataset.json:', e)
  }
  return datasetCache || []
}

function getChapterIndex(dataset) {
  if (chapterIndexCache) return chapterIndexCache
  const index = {}
  for (let k = 1; k <= 6; k++) {
    index[k] = {}
    for (let b = 1; b <= 8; b++) {
      index[k][b] = {
        kelas: k,
        bab: b,
        title: '',
        cp: '',
        soal1: null,
        soal2: null
      }
    }
  }

  for (const item of dataset) {
    const m = (item.id_data || '').match(/^K(\d)-(?:KUIS-M|GAB-B)(\d+)-S([12])/i)
    if (m) {
      const k = parseInt(m[1])
      const b = parseInt(m[2])
      const s = m[3]
      if (index[k] && index[k][b]) {
        const ch = index[k][b]
        if (s === '1') ch.soal1 = item
        if (s === '2') ch.soal2 = item

        if (!ch.title && item.capaian_pembelajaran) {
          const mTitle = item.capaian_pembelajaran.match(/\((.*?)\)/)
          if (mTitle) ch.title = mTitle[1].trim()
          ch.cp = item.capaian_pembelajaran.trim()
        }
      }
    }
  }
  chapterIndexCache = index
  return index
}

function parseKelasBabIntent(query) {
  const lower = query.toLowerCase().replace(/[^a-z0-9\s]/g, ' ')
  let kelas = null
  let bab = null

  // Pattern 1: kelas X ... bab Y / materi Y
  let m = lower.match(/\bkelas\s*(\d+|satu|dua|tiga|empat|lima|enam|vi|iv|v|iii|ii|i)\b[\s\S]*?\b(?:bab|materi)\s*(\d+|satu|dua|tiga|empat|lima|enam|tujuh|delapan|viii|vii|vi|iv|v|iii|ii|i)\b/i)
  if (m) {
    kelas = parseInt(m[1]) || KELAS_MAP[m[1]]
    bab = parseInt(m[2]) || BAB_MAP[m[2]]
  }

  // Pattern 2: bab Y / materi Y ... kelas X
  if (!kelas || !bab) {
    m = lower.match(/\b(?:bab|materi)\s*(\d+|satu|dua|tiga|empat|lima|enam|tujuh|delapan|viii|vii|vi|iv|v|iii|ii|i)\b[\s\S]*?\bkelas\s*(\d+|satu|dua|tiga|empat|lima|enam|vi|iv|v|iii|ii|i)\b/i)
    if (m) {
      bab = parseInt(m[1]) || BAB_MAP[m[1]]
      kelas = parseInt(m[2]) || KELAS_MAP[m[2]]
    }
  }

  // Pattern 3: kX bY / kX mY
  if (!kelas || !bab) {
    m = lower.match(/\bk(\d)\b[\s\S]*?\b(?:b|m)(?:ab|ateri)?\s*(\d)\b/i)
    if (m) {
      kelas = parseInt(m[1])
      bab = parseInt(m[2])
    }
  }

  if (kelas >= 1 && kelas <= 6 && bab >= 1 && bab <= 8) {
    return { kelas, bab }
  }

  // Pattern 4: query whole class (e.g. "materi kelas 2 apa aja?", "daftar bab di kelas 4", "semua bab kelas 3", "kelas 1")
  const mKelasOnly = lower.match(/\bkelas\s*(\d+|satu|dua|tiga|empat|lima|enam|vi|iv|v|iii|ii|i)\b/i)
  if (mKelasOnly) {
    const kOnly = parseInt(mKelasOnly[1]) || KELAS_MAP[mKelasOnly[1]]
    const hasBabNumber = /\b(?:bab|materi)\s*(\d+|satu|dua|tiga|empat|lima|enam|tujuh|delapan|viii|vii|vi|iv|v|iii|ii|i)\b/i.test(lower)
    if (!hasBabNumber && kOnly >= 1 && kOnly <= 6) {
      const isAskingCurriculumList = /^(?:materi\s+)?kelas\s*\w+$/i.test(lower.trim()) ||
        /daftar|apa saja|apa aja|ada apa|sebutkan|kurikulum|semua bab|pelajaran apa|belajar apa|bab/i.test(lower)
      if (isAskingCurriculumList) {
        return { kelas: kOnly, bab: null }
      }
    }
  }

  return null
}

function handleClassOrChapterQuery(query, intent, dataset) {
  const { kelas, bab } = intent
  const chapterIdx = getChapterIndex(dataset)

  // Case A: Query whole class (e.g. "daftar bab kelas 2", "materi kelas 1 apa saja?")
  if (kelas && !bab) {
    let out = `📚 **Daftar Materi PRISMA Kelas ${kelas} (8 Bab)** 🌟\n\n`
    for (let b = 1; b <= 8; b++) {
      const ch = chapterIdx[kelas] && chapterIdx[kelas][b]
      const title = ch && ch.title ? ch.title : `Materi ${b}`
      out += `• **Bab ${b}**: *${title}*\n`
    }
    out += `\nKamu mau pelajari bab berapa? Tanya misalnya: *"Materi kelas ${kelas} bab 1"* ya! ✨`
    return {
      sumber: 'lokal_csv',
      status: 'success',
      confidence: 1.0,
      jawaban: out,
      metadata: { kelas: `Kelas ${kelas}`, bab: 'Semua Bab' }
    }
  }

  const ch = chapterIdx[kelas] && chapterIdx[kelas][bab]
  if (!ch) return null

  const lower = query.toLowerCase()

  // Case B: Soal 1
  if (/soal\s*1|pertanyaan\s*1|kuis\s*1/i.test(lower)) {
    const s1 = ch.soal1
    if (s1) {
      const qText = s1.pertanyaan_atau_topik.replace(/^Cara menyelesaikan Soal \d+ Materi \d+ \([^)]+\) Kelas \d+:\s*/i, '')
      return {
        sumber: 'lokal_csv',
        status: 'success',
        confidence: 1.0,
        jawaban: `📝 **Soal 1 (Kelas ${kelas} Bab ${bab}: ${ch.title})**:\n\n${qText}\n\n💡 **Kunci Jawaban & Pembahasan:**\n${cleanJawaban(s1.jawaban)}`,
        metadata: { id_data: s1.id_data, kelas: s1.kelas, topik: s1.pertanyaan_atau_topik }
      }
    }
  }

  // Case C: Soal 2
  if (/soal\s*2|pertanyaan\s*2|kuis\s*2/i.test(lower)) {
    const s2 = ch.soal2
    if (s2) {
      const qText = s2.pertanyaan_atau_topik.replace(/^Cara menyelesaikan Soal \d+ Materi \d+ \([^)]+\) Kelas \d+:\s*/i, '')
      return {
        sumber: 'lokal_csv',
        status: 'success',
        confidence: 1.0,
        jawaban: `📝 **Soal 2 (Kelas ${kelas} Bab ${bab}: ${ch.title})**:\n\n${qText}\n\n💡 **Kunci Jawaban & Pembahasan:**\n${cleanJawaban(s2.jawaban)}`,
        metadata: { id_data: s2.id_data, kelas: s2.kelas, topik: s2.pertanyaan_atau_topik }
      }
    }
  }

  // Case D: Kunci Jawaban / Pembahasan
  if (/kunci\s*jawaban|pembahasan|jawaban\s*soal|kunci\s*soal/i.test(lower)) {
    const s1 = ch.soal1
    const s2 = ch.soal2
    let out = `💡 **Kunci Jawaban & Pembahasan Lengkap Kelas ${kelas} Bab ${bab} (${ch.title})**:\n\n`
    if (s1) {
      const q1 = s1.pertanyaan_atau_topik.replace(/^Cara menyelesaikan Soal \d+ Materi \d+ \([^)]+\) Kelas \d+:\s*/i, '')
      out += `1️⃣ **Soal 1:** ${q1}\n👉 **Pembahasan:** ${cleanJawaban(s1.jawaban)}\n\n`
    }
    if (s2) {
      const q2 = s2.pertanyaan_atau_topik.replace(/^Cara menyelesaikan Soal \d+ Materi \d+ \([^)]+\) Kelas \d+:\s*/i, '')
      out += `2️⃣ **Soal 2:** ${q2}\n👉 **Pembahasan:** ${cleanJawaban(s2.jawaban)}`
    }
    return {
      sumber: 'lokal_csv',
      status: 'success',
      confidence: 1.0,
      jawaban: out.trim(),
      metadata: { kelas: `Kelas ${kelas}`, bab: `Bab ${bab}`, topik: 'Kunci Jawaban' }
    }
  }

  // Case E: General Chapter Overview (100% matched from dataset.csv)
  let out = `✨ **Materi PRISMA Kelas ${kelas} Bab ${bab}: ${ch.title}** ✨\n\n`
  out += `📖 **Topik Cerita & Materi:**\n*${ch.title}*\n\n`
  if (ch.soal1) {
    const q1 = ch.soal1.pertanyaan_atau_topik.replace(/^Cara menyelesaikan Soal \d+ Materi \d+ \([^)]+\) Kelas \d+:\s*/i, '')
    out += `1️⃣ **Latihan Soal 1:**\n${q1}\n\n`
  }
  if (ch.soal2) {
    const q2 = ch.soal2.pertanyaan_atau_topik.replace(/^Cara menyelesaikan Soal \d+ Materi \d+ \([^)]+\) Kelas \d+:\s*/i, '')
    out += `2️⃣ **Latihan Soal 2:**\n${q2}\n\n`
  }
  out += `Kamu bisa tanya langsung ke Kak Defi:\n`
  out += `👉 *"kunci jawaban kelas ${kelas} bab ${bab}"*\n`
  out += `👉 *"soal 1 kelas ${kelas} bab ${bab}"*\n`
  out += `👉 *"soal 2 kelas ${kelas} bab ${bab}"*\n\n`
  out += `Yuk coba kerjakan kuisnya di PRISMA! Semangat belajar ya! 🚀`

  return {
    sumber: 'lokal_csv',
    status: 'success',
    confidence: 1.0,
    jawaban: out,
    metadata: { kelas: `Kelas ${kelas}`, bab: `Bab ${bab}`, topik: ch.title }
  }
}

export async function searchDefiDataset(query, filterKelas = null, filterKategori = null) {
  const dataset = await getClientDataset()
  if (!dataset || !dataset.length) return null

  // 1. Prioritas Utama: Deteksi Spesifik Kelas & Bab
  const intent = parseKelasBabIntent(query)
  if (intent) {
    const chapterResult = handleClassOrChapterQuery(query, intent, dataset)
    if (chapterResult) return chapterResult
  }

  // 2. Ekstraksi Kata Kunci Konsep (unik per konsep agar kata ganda/sinonim tidak menggelembungkan skor)
  const clean = query.toLowerCase().replace(/[^a-z0-9\s]/g, ' ')

  // Inferred filter kelas dari kata 'kelas X' jika ada
  let inferredKelas = filterKelas && filterKelas !== 'Semua' ? filterKelas : null
  let cleanForTokens = clean
  if (!inferredKelas) {
    const mK = clean.match(/\bkelas\s*([1-6]|satu|dua|tiga|empat|lima|enam)\b/i)
    if (mK) {
      const kNum = parseInt(mK[1]) || KELAS_MAP[mK[1]]
      if (kNum) {
        inferredKelas = `Kelas ${kNum}`
        cleanForTokens = clean.replace(/\bkelas\s*([1-6]|satu|dua|tiga|empat|lima|enam)\b/ig, ' ')
      }
    }
  } else {
    cleanForTokens = clean.replace(/\bkelas\s*([1-6]|satu|dua|tiga|empat|lima|enam)\b/ig, ' ')
  }

  const allWords = cleanForTokens.split(/\s+/).filter(w => w.length > 0 && !INDO_STOPWORDS.has(w))
  const uniqueContentWords = [...new Set(
    allWords.filter(w => !GENERIC_QUERY_WORDS.has(w) && !STRUCTURAL_WORDS.has(w))
  )]

  // Jika tidak ada kata subjek materi yang jelas, serahkan ke AI / fallback jujur
  if (uniqueContentWords.length === 0) return null

  // Kelompokkan setiap konsep dengan lemma + sinonimnya (1 konsep hanya dihitung maks. 1 kali)
  const conceptGroups = []
  const seenLemmas = new Set()
  for (const w of uniqueContentWords) {
    const lemma = INDO_LEMMA_MAP[w] || w
    if (seenLemmas.has(lemma)) continue
    seenLemmas.add(lemma)
    const variants = new Set([w, lemma])
    if (SYNONYMS[lemma]) {
      for (const syn of SYNONYMS[lemma]) variants.add(syn)
    }
    conceptGroups.push({ lemma, variants: [...variants] })
  }

  if (conceptGroups.length === 0) return null

  const hasWord = (text, word) => {
    if (!text || !word) return false
    const esc = word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    return new RegExp(`(?<![a-z0-9])${esc}(?![a-z0-9])`, 'i').test(text)
  }

  let best = null
  let bestScore = 0
  let bestMatchedConcepts = 0

  for (const item of dataset) {
    // Filter kelas jika dipilih atau terdeteksi
    if (inferredKelas && item.kelas && item.kelas.toLowerCase() !== inferredKelas.toLowerCase()) {
      continue
    }
    // Filter kategori jika ada
    if (filterKategori && item.kategori && item.kategori !== filterKategori && item.kategori !== 'gabungan') {
      continue
    }

    let score = 0
    const topic = (item.pertanyaan_atau_topik || '').toLowerCase()
    const keywords = (item.kata_kunci || '').toLowerCase()

    // Cocok persis seluruh frasa materi
    if (clean.trim().length > 8 && topic.includes(clean.trim())) {
      score += 45
    }

    let matchedConcepts = 0
    for (const group of conceptGroups) {
      let groupScore = 0
      for (const variant of group.variants) {
        if (hasWord(topic, variant)) {
          groupScore = Math.max(groupScore, 15.0)
        } else if (hasWord(keywords, variant)) {
          groupScore = Math.max(groupScore, 9.0)
        }
      }
      if (groupScore > 0) {
        matchedConcepts++
        score += groupScore
      }
    }

    // Wajib ada kecocokan konsep nyata
    if (matchedConcepts === 0) continue

    // Ketat: cegah 1 kata umum (mis. "simbol") memaksa jawaban materi yang tidak nyambung (mis. "persen")
    const conceptCoverage = matchedConcepts / conceptGroups.length
    if (conceptGroups.length === 2 && matchedConcepts < 2) continue
    if (conceptGroups.length >= 3 && conceptCoverage < 0.6) continue

    // Jika user menanyakan aspek khusus (makna/simbol/lambang/perbedaan), pastikan topik dataset memang membahasnya
    const nuancedTerms = ['makna', 'simbol', 'lambang', 'perbedaan', 'beda']
    const asksNuance = nuancedTerms.some(t => hasWord(clean, t))
    if (asksNuance && !nuancedTerms.some(t => hasWord(topic, t) || hasWord(keywords, t))) {
      continue
    }

    // Nilai tambahan untuk kata pelengkap jika materi utama sudah cocok
    for (const w of allWords.filter(w => GENERIC_QUERY_WORDS.has(w))) {
      if (hasWord(topic, w)) score += 2.0
    }

    if (score > bestScore) {
      bestScore = score
      best = item
      bestMatchedConcepts = matchedConcepts
    }
  }

  const minScore = conceptGroups.length >= 2 ? 24.0 : 15.0
  if (best && bestScore >= minScore && bestMatchedConcepts > 0) {
    return {
      sumber: 'lokal_csv',
      status: 'success',
      confidence: Math.min(1.0, Math.round((bestScore / 45) * 100) / 100),
      jawaban: cleanJawaban(best.jawaban),
      metadata: {
        id_data: best.id_data,
        kelas: best.kelas,
        kategori: best.kategori,
        topik: best.pertanyaan_atau_topik,
        capaian_pembelajaran: best.capaian_pembelajaran,
        score: bestScore
      }
    }
  }

  return null
}

// ── 9. Integrasi Gemini Vision & AI Langsung dari Browser ──────────────────
export async function askGeminiWeb(prompt, base64Photo = null, mimeType = 'image/jpeg', kelas = '', extraSystemRules = '', options = {}) {
  const apiKey = DEFAULT_GEMINI_KEY
  if (!apiKey) {
    console.warn('[Gemini Web] API Key belum disetel di VITE_GEMINI_API_KEY')
    return null
  }

  try {
    const parts = []

    // Tambahkan persona sistem + aturan guardrail / scaffolding bila ada
    const baseSystem = options.systemOverride || (options.revealAnswer ? DEFI_ANSWER_PROMPT : (base64Photo ? DEFI_VISION_PROMPT : DEFI_SYSTEM_PROMPT))
    const systemPrompt = extraSystemRules ? `${baseSystem}\n\n${extraSystemRules}` : baseSystem
    const contextualPrompt = `Konteks siswa: ${kelas || 'Siswa SD umum'}.\nPertanyaan: ${prompt || 'Jawab pertanyaan ini ya Kak Defi!'}`

    parts.push({ text: `${systemPrompt}\n\nPertanyaan siswa: ${contextualPrompt}` })

    // Jika ada foto yang diunggah (OCR / Pembacaan Gambar)
    if (base64Photo) {
      const cleanBase64 = base64Photo.replace(/^data:image\/[a-zA-Z0-9+.-]+;base64,/, '')
      parts.push({
        inlineData: {
          mimeType: mimeType || 'image/jpeg',
          data: cleanBase64
        }
      })
    }

    const payload = {
      contents: [{ parts }],
      generationConfig: {
        temperature: options.temperature ?? (base64Photo ? 0.2 : 0.3),
        maxOutputTokens: options.maxOutputTokens ?? (base64Photo ? 500 : 180)
      }
    }

    // Model Google Gemini yang aktif dan mendukung teks + Vision OCR
    const candidateModels = [
      'gemini-flash-lite-latest',
      'gemini-3.5-flash-lite',
      'gemini-3.8-flash',
      'gemini-flash-latest'
    ]

    const timeoutMs = base64Photo ? 25000 : 10000

    for (const modelName of candidateModels) {
      try {
        const controller = new AbortController()
        const timeoutId = setTimeout(() => controller.abort(), timeoutMs)

        const resp = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${modelName}:generateContent?key=${apiKey}`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json'
          },
          body: JSON.stringify(payload),
          signal: controller.signal
        })

        clearTimeout(timeoutId)

        if (resp.ok) {
          const data = await resp.json()
          const textOut = data?.candidates?.[0]?.content?.parts?.[0]?.text
          if (textOut && textOut.trim()) {
            return options.rawOutput ? textOut.trim() : cleanJawaban(textOut)
          }
        } else {
          const errBody = await resp.json().catch(() => ({}))
          console.warn(`[Gemini Web] Model ${modelName} HTTP ${resp.status}:`, errBody?.error?.message || resp.statusText)
        }
      } catch (e) {
        console.warn(`[Gemini Web] Model ${modelName} gagal:`, e?.message || e)
      }
    }
  } catch (err) {
    console.error('[Gemini Web] Error calling Gemini API directly:', err)
  }

  return null
}
