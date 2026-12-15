/**
 * PRISMA Chatbot Defi - Client Service (Native Web Engine)
 * Menggabungkan:
 * - Pagar pembatas konteks (guardrail) & perlindungan rahasia sistem
 * - Panduan teknik bertanya (rumus TANYA)
 * - Scaffolding / petunjuk bertahap (tingkat 1 -> 2 -> 3)
 * - Kalkulator matematika dinamis & pencarian dataset (301 materi SD + pengetahuan umum)
 * - Gemini AI Cloud (teks & OCR foto) bila tersedia
 */

import {
  solveDynamicMath,
  searchDefiDataset,
  askGeminiWeb,
  getClientDataset
} from './defiWebEngine'
import { loadPracticeTopicBank } from './practiceQuestionBank'
import {
  checkContext,
  parseLlmGuardrail,
  GUARDRAIL_SYSTEM_RULES,
  buildRefusalResponse,
  analyzePrompt,
  needsScaffolding,
  getHintLevel,
  scaffoldingInstruction,
  hintFromExplanation,
  offlineConceptHint,
  PANDUAN_PROMPTING,
  MAKS_TINGKAT_BANTUAN,
  createPracticeQuiz,
  parseAiPracticeQuestions,
  topikKeOperasi,
  submitPracticeAnswer,
  requestPracticeHint,
  getPracticeSummary
} from './defiPedagogi'

export { PANDUAN_PROMPTING, submitPracticeAnswer, requestPracticeHint, getPracticeSummary }

export async function generatePracticeQuiz(options = {}) {
  const cleanTopik = String(options.topik || '').trim()
  const targetCount = Math.max(1, Math.min(10, Number(options.jumlah) || 5))
  const isMathTopic = Boolean(topikKeOperasi(cleanTopik))
  const [dataset, practiceBank] = await Promise.all([
    getClientDataset(),
    isMathTopic ? Promise.resolve(null) : loadPracticeTopicBank(cleanTopik)
  ])
  const baseResult = createPracticeQuiz({ ...options, dataset, practiceBank })
  if (baseResult?.blocked) return baseResult

  // Untuk topik non-matematika: prioritaskan Gemini AI agar soal selalu dinamis
  // sesuai kombinasi tepat (topik × kelas 1–6 × tingkat mudah/sedang/sulit × jumlah).
  // Jika Gemini tidak tersedia/gagal, jatuh ke bank soal per-kelas & tingkat yang berbeda tiap kelas.
  if (!isMathTopic) {
    const kelas = options.kelas || 'Kelas 3'
    const tingkat = options.tingkat || 'sedang'
    const aiPrompt =
      `Buatkan tepat ${targetCount} soal latihan URAIAN SINGKAT (BUKAN pilihan ganda, tanpa opsi A/B/C/D) ` +
      `untuk siswa SD ${kelas} tingkat kesulitan ${tingkat.toUpperCase()} tentang topik "${cleanTopik}". ` +
      `Soal harus sesuai level kognitif ${kelas} dan tingkat ${tingkat} (mudah=ingatan/konsep dasar, sedang=pemahaman/penerapan, sulit=analisis/contoh/alasan). ` +
      `Semua soal WAJIB sesuai topik "${cleanTopik}". ` +
      `Balas HANYA dengan array JSON valid tanpa markdown dengan format:\n` +
      `[{"pertanyaan":"...","kunci":"...","kata_kunci_penilaian":["kata1","kata2"],"pembahasan":"...","petunjuk":["petunjuk 1 tanpa membocorkan jawaban","petunjuk 2","petunjuk 3"]}]`
    const aiRaw = await askGeminiWeb(aiPrompt, null, null, kelas, GUARDRAIL_SYSTEM_RULES, {
      systemOverride: 'Kamu pembuat soal SD berbahasa Indonesia. Balas HANYA array JSON valid sesuai format. Dilarang membuat pilihan ganda.',
      maxOutputTokens: Math.min(4096, Math.max(1200, targetCount * 320)),
      temperature: 0.45,
      rawOutput: true
    })
    const aiQuiz = parseAiPracticeQuestions(aiRaw, { topik: cleanTopik, kelas, tingkat, targetCount })
    if (aiQuiz) {
      if (aiQuiz.soal.length >= targetCount || !baseResult.soal.length) return aiQuiz
      const existingQs = new Set(aiQuiz.soal.map((s) => s.pertanyaan.toLowerCase().trim()))
      const merged = [...aiQuiz.soal]
      for (const s of baseResult.soal) {
        if (merged.length >= targetCount) break
        const key = String(s.pertanyaan || '').toLowerCase().trim()
        if (key && !existingQs.has(key)) {
          existingQs.add(key)
          merged.push({ ...s, nomor: merged.length + 1 })
        }
      }
      const progres = {}
      merged.forEach((s) => {
        progres[s.nomor] = { percobaan: 0, petunjuk_dipakai: 0, selesai: false, benar: false }
      })
      return { ...aiQuiz, soal: merged, progres }
    }
  }

  return baseResult
}

const SESSION_KEY = 'prisma_defi_session_id'

export function getChatSessionId() {
  try {
    let id = sessionStorage.getItem(SESSION_KEY)
    if (!id) {
      id = typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `defi-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
      sessionStorage.setItem(SESSION_KEY, id)
    }
    return id
  } catch {
    return 'local-session'
  }
}

export function checkPromptDraft(text) {
  return analyzePrompt(text)
}

function buildScaffoldingMeta(active, level) {
  if (!active) return null
  const isHeld = level < MAKS_TINGKAT_BANTUAN
  return {
    aktif: true,
    tingkat: level,
    jawaban_ditahan: isHeld,
    tingkat_berikutnya: isHeld ? level + 1 : null
  }
}

function buildPromptGuideMeta(analysis) {
  if (!analysis?.perlu_perbaikan) return null
  return {
    jenis: analysis.jenis,
    tips: analysis.tips,
    contoh_perbaikan: analysis.contoh_perbaikan
  }
}

/**
 * Cek status kesehatan Defi Engine
 */
export async function checkChatbotStatus() {
  const dataset = await getClientDataset()
  return {
    isOnline: true,
    totalMateri: dataset.length || 301,
    mode: 'native_web'
  }
}

/**
 * Kirim pesan teks ke Chatbot Defi (Native Web Engine)
 */
export async function sendChatText({
  pertanyaan,
  kelas = '',
  kategori = '',
  mode = 'belajar',
  tingkatBantuan = null,
  idSesi = null
}) {
  if (!pertanyaan || !pertanyaan.trim()) {
    return {
      success: false,
      jawaban: 'Pertanyaan tidak boleh kosong ya sahabat!',
      sumber: 'system',
      status: 'error'
    }
  }

  const clean = pertanyaan.trim()
  const lower = clean.toLowerCase()
  const sessionId = idSesi || getChatSessionId()

  // ── 1. Guardrail (pagar topik & rahasia sistem) ───────────────────────────
  const blocked = checkContext(clean)
  if (blocked) {
    return blocked
  }

  // ── 2. Sapaan Ramah & Basa-basi Ringan (0 ms, lokal) ──────────────────────
  if (/^(halo|hai|pagi|siang|sore|malam|assalamualaikum|tes|test|hai kak|halo kak|siapa kamu|terima kasih|makasih|makasi|thanks|ok|oke|sip|dadah|bye)\b/.test(lower)) {
    let sapaan = 'Halo sahabat pintar PRISMA! Aku **Kak Defi**, teman belajarmu. Kamu bisa tanya soal matematika (misal: **"100 - 5"** atau **"10 x 10"**), materi pelajaran SD, pengetahuan umum, atau kirim foto soalmu hari ini.'
    if (/terima kasih|makasih|makasi|thanks/.test(lower)) {
      sapaan = 'Sama-sama sahabat pintar! Kak Defi senang sekali bisa membantumu belajar. Tetap semangat dan jangan ragu bertanya lagi ya!'
    } else if (/siapa kamu/.test(lower)) {
      sapaan = 'Aku **Kak Defi**, teman belajar dari **PRISMA**. Aku siap membantumu memahami pelajaran SD, berhitung langkah demi langkah, dan belajar dari foto soalmu!'
    }
    return {
      sumber: 'system_greeting',
      status: 'success',
      jawaban: sapaan
    }
  }

  // ── 3. Analisis Teknik Prompting & Deteksi Scaffolding ────────────────────
  const analysis = analyzePrompt(clean)
  const promptGuide = buildPromptGuideMeta(analysis)
  const useScaffolding = needsScaffolding(clean, mode, analysis)
  const hintLevel = useScaffolding ? getHintLevel(tingkatBantuan, sessionId, clean) : null
  const scaffoldingMeta = buildScaffoldingMeta(useScaffolding, hintLevel)

  // ── 4. Kalkulator Matematika Dinamis (0 ms, lokal) ────────────────────────
  const mathResult = solveDynamicMath(clean, kelas)
  if (mathResult) {
    if (useScaffolding && hintLevel < MAKS_TINGKAT_BANTUAN) {
      return {
        sumber: 'scaffolding_math',
        status: 'success',
        confidence: 1.0,
        jawaban: hintLevel <= 1
          ? 'Defi belum kasih hasil akhirnya dulu ya, kita coba pikirkan bersama! Perhatikan angka dan tanda hitungnya, lalu kerjakan langkah pertamanya dulu. Menurutmu operasi apa yang harus dipakai pertama?'
          : 'Petunjuk kedua dari Defi: pecah angkanya menjadi puluhan dan satuan agar lebih mudah dihitung, lalu selesaikan langkah terakhirnya sendiri. Kamu sudah dekat sekali!',
        scaffolding: scaffoldingMeta,
        panduan_prompt: promptGuide,
        metadata: mathResult.metadata || {}
      }
    }
    return {
      ...mathResult,
      scaffolding: scaffoldingMeta,
      panduan_prompt: promptGuide
    }
  }

  // ── 5. Pencarian Dataset Lokal (301 materi SD + pengetahuan umum) ────────
  const datasetResult = await searchDefiDataset(clean, kelas, kategori)
  if (datasetResult && datasetResult.jawaban) {
    if (useScaffolding && /kunci\s+jawaban|jawaban\s+yang\s+benar|kuis/i.test(datasetResult.jawaban)) {
      return {
        ...datasetResult,
        jawaban: hintFromExplanation(datasetResult.jawaban, hintLevel),
        scaffolding: scaffoldingMeta,
        panduan_prompt: promptGuide
      }
    }
    return {
      ...datasetResult,
      scaffolding: scaffoldingMeta,
      panduan_prompt: promptGuide
    }
  }

  // ── 6. Pertanyaan Terlalu Pendek Tanpa Gemini ─────────────────────────────
  const words = lower.split(/\s+/).filter((w) => w.length > 1)
  if (words.length <= 2 && !clean.includes('?') && !/hitung|cara|arti/.test(lower)) {
    return {
      sumber: 'client_fallback',
      status: 'success',
      jawaban: 'Halo! Supaya Kak Defi bisa membantu lebih tepat, coba tulis pertanyaanmu lebih lengkap ya. Misalnya "Apa itu fotosintesis?" atau "Bagaimana cara menghitung 24 x 5?".',
      panduan_prompt: promptGuide
    }
  }

  // ── 7. Gemini AI Cloud (dengan Guardrail & Scaffolding) ───────────────────
  const isRevealStep = useScaffolding && hintLevel >= MAKS_TINGKAT_BANTUAN
  const extraRules = useScaffolding
    ? `${GUARDRAIL_SYSTEM_RULES}\n\n${scaffoldingInstruction(hintLevel)}`
    : GUARDRAIL_SYSTEM_RULES
  const basePromptForLlm = analysis.perlu_perbaikan ? analysis.pertanyaan_diperjelas : clean
  const promptForLlm = isRevealStep
    ? `${basePromptForLlm}\n\nSiswa sudah mencoba dan menekan tombol "Tunjukkan Jawaban". WAJIB tuliskan pembahasan lengkap langkah demi langkah (step-by-step) BESERTA jawaban akhirnya secara jelas. JANGAN menahan jawaban lagi dan JANGAN bertanya balik "berapa hasilnya?".`
    : basePromptForLlm
  const geminiRaw = await askGeminiWeb(promptForLlm, null, null, kelas, extraRules, {
    revealAnswer: isRevealStep,
    maxOutputTokens: isRevealStep ? 500 : undefined
  })
  if (geminiRaw) {
    const { text: cleanAnswer, isOutOfContext } = parseLlmGuardrail(geminiRaw)
    if (isOutOfContext) {
      return buildRefusalResponse('di_luar_konteks', cleanAnswer || 'Maaf ya, pertanyaan itu di luar materi pelajaran SD.', false)
    }
    return {
      sumber: 'gemini_ai',
      status: 'success',
      confidence: 1.0,
      jawaban: cleanAnswer,
      scaffolding: scaffoldingMeta,
      panduan_prompt: promptGuide,
      metadata: { kelas: kelas || 'Semua Kelas' }
    }
  }

  // ── 8. Fallback Scaffolding / Edukatif Lokal ──────────────────────────────
  if (useScaffolding) {
    return {
      sumber: 'scaffolding_offline',
      status: 'success',
      jawaban: offlineConceptHint(clean, hintLevel, datasetResult?.jawaban || null, analysis.pilihan_ganda),
      scaffolding: scaffoldingMeta,
      panduan_prompt: promptGuide
    }
  }

  return {
    sumber: 'client_fallback',
    status: 'not_found',
    jawaban: 'Maaf ya, Kak Defi belum menemukan materi yang pas untuk pertanyaan itu di bank materi PRISMA. Kamu bisa coba tulis kata kunci yang lebih spesifik, atau tanyakan langsung ke Ibu/Bapak Guru.',
    panduan_prompt: promptGuide,
    metadata: {
      saran_pertanyaan: ['Apa itu fotosintesis?', 'Sebutkan sila-sila Pancasila!', 'Apa itu ide pokok paragraf?']
    }
  }
}

/**
 * Kompresi dan resize gambar di browser (maks 1024px, JPEG 80%)
 */
function compressImageForVision(file, maxDim = 1024, quality = 0.8) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const dataUrl = reader.result
      const img = new Image()
      img.onload = () => {
        try {
          let { width, height } = img
          if (width > maxDim || height > maxDim) {
            if (width >= height) {
              height = Math.round((height * maxDim) / width)
              width = maxDim
            } else {
              width = Math.round((width * maxDim) / height)
              height = maxDim
            }
          }
          const canvas = document.createElement('canvas')
          canvas.width = width
          canvas.height = height
          const ctx = canvas.getContext('2d')
          ctx.fillStyle = '#FFFFFF'
          ctx.fillRect(0, 0, width, height)
          ctx.drawImage(img, 0, 0, width, height)
          const compressed = canvas.toDataURL('image/jpeg', quality)
          resolve({ base64Data: compressed, mimeType: 'image/jpeg' })
        } catch {
          resolve({ base64Data: dataUrl, mimeType: file.type || 'image/jpeg' })
        }
      }
      img.onerror = () => resolve({ base64Data: dataUrl, mimeType: file.type || 'image/jpeg' })
      img.src = dataUrl
    }
    reader.onerror = (err) => reject(err)
    reader.readAsDataURL(file)
  })
}

export async function sendChatPhoto({
  foto,
  pertanyaan = '',
  kelas = '',
  mode = 'belajar',
  tingkatBantuan = null,
  idSesi = null
}) {
  if (!foto) {
    return {
      success: false,
      jawaban: 'Silakan pilih foto soal yang ingin kamu tanyakan ya sahabat!',
      sumber: 'system',
      status: 'error'
    }
  }

  if (pertanyaan && pertanyaan.trim()) {
    const blocked = checkContext(pertanyaan.trim())
    if (blocked) {
      return { success: false, ...blocked }
    }
  }

  const sessionId = idSesi || getChatSessionId()
  const analysis = analyzePrompt(pertanyaan || '')
  // Foto soal/kuis (seperti screenshot halaman kuis) selalu dibimbing bertahap agar tidak membocorkan jawaban
  const photoAnalysis = { ...analysis, terdeteksi_soal: true }
  const useScaffolding = needsScaffolding(pertanyaan || '', mode, photoAnalysis)
  const hintLevel = useScaffolding ? getHintLevel(tingkatBantuan, sessionId, pertanyaan || 'foto_soal') : null
  const scaffoldingMeta = buildScaffoldingMeta(useScaffolding, hintLevel)

  try {
    const { base64Data, mimeType } = await compressImageForVision(foto)
    const isRevealStep = useScaffolding && hintLevel >= MAKS_TINGKAT_BANTUAN
    const basePhotoPrompt =
      pertanyaan ||
      'Tolong baca tulisan tangan atau teks soal pada foto ini dengan teliti (OCR).'
    const promptText = isRevealStep
      ? `${basePhotoPrompt}\n\nSiswa sudah mencoba dan menekan tombol "Tunjukkan Jawaban". WAJIB baca soal pada foto, jelaskan pembahasan lengkap langkah demi langkah (step-by-step), dan tuliskan jawaban akhirnya dengan jelas (contoh: "Jawaban Akhir: ..."). JANGAN menahan jawaban lagi dan JANGAN bertanya balik "berapa hasilnya?".`
      : useScaffolding && hintLevel === 2
        ? `${basePhotoPrompt}\n\nSiswa belum paham di langkah pertama. Berikan pembahasan kedua yang lebih jelas dan runtut langkah demi langkah (step-by-step), tanpa menulis jawaban akhir, lalu beri semangat agar siswa mencoba sendiri.`
        : `${basePhotoPrompt}\n\nBerikan petunjuk langkah awal pengerjaan tanpa langsung membocorkan jawaban akhir, lalu beri semangat agar siswa mencoba sendiri.`
    const extraRules = useScaffolding
      ? `${GUARDRAIL_SYSTEM_RULES}\n\n${scaffoldingInstruction(hintLevel)}`
      : GUARDRAIL_SYSTEM_RULES

    const visionRaw = await askGeminiWeb(promptText, base64Data, mimeType, kelas, extraRules, {
      revealAnswer: isRevealStep
    })
    if (visionRaw) {
      const { text: cleanAnswer, isOutOfContext } = parseLlmGuardrail(visionRaw)
      if (isOutOfContext) {
        return {
          success: false,
          ...buildRefusalResponse('di_luar_konteks', cleanAnswer || 'Maaf ya, foto ini tampak di luar materi pelajaran SD.', false)
        }
      }
      return {
        success: true,
        jawaban: cleanAnswer,
        sumber: 'gemini_vision',
        status: 'success',
        scaffolding: scaffoldingMeta
      }
    }

    return {
      success: false,
      jawaban: 'Kak Defi sudah memeriksa fotomu tapi belum berhasil membaca tulisannya dengan jelas. Pastikan foto cukup terang, tidak buram, dan coba ambil dari jarak lebih dekat ya.',
      sumber: 'client_fallback',
      status: 'warning'
    }
  } catch (err) {
    console.error('[Defi Chatbot] Photo processing failed:', err)
    return {
      success: false,
      jawaban: 'Terjadi kendala saat memproses foto. Pastikan koneksi internet stabil dan coba unggah kembali fotomu ya.',
      sumber: 'client_fallback',
      status: 'error'
    }
  }
}

/**
 * Text-to-Speech (Membaca jawaban Defi dengan suara ramah)
 */
let currentUtterance = null

export function speakText(text, onEnd) {
  if (!('speechSynthesis' in window)) return false
  stopSpeech()

  const clean = text.replace(/[*_#`~[\]()]/g, ' ').replace(/\s+/g, ' ').trim()
  if (!clean) return false

  const utter = new SpeechSynthesisUtterance(clean)
  utter.lang = 'id-ID'
  utter.rate = 0.95
  utter.pitch = 1.05

  const voices = window.speechSynthesis.getVoices()
  const idVoice = voices.find((v) => v.lang.includes('id') || v.lang.includes('ID'))
  if (idVoice) utter.voice = idVoice

  utter.onend = () => {
    currentUtterance = null
    if (onEnd) onEnd()
  }
  utter.onerror = () => {
    currentUtterance = null
    if (onEnd) onEnd()
  }

  currentUtterance = utter
  window.speechSynthesis.speak(utter)
  return true
}

export function stopSpeech() {
  if ('speechSynthesis' in window) {
    window.speechSynthesis.cancel()
  }
  currentUtterance = null
}

export function isSpeaking() {
  return 'speechSynthesis' in window && window.speechSynthesis.speaking
}
