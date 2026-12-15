<script setup>
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import {
  X,
  Send,
  Image as ImageIcon,
  Volume2,
  VolumeX,
  Sparkles,
  RotateCcw,
  Bot,
  ChevronDown,
  CheckCircle2,
  AlertCircle,
  Calculator,
  BookOpen,
  MessageCircle,
  HelpCircle,
  Maximize2,
  Minimize2
} from '@lucide/vue'
import {
  checkChatbotStatus,
  sendChatText,
  sendChatPhoto,
  speakText,
  stopSpeech,
  isSpeaking,
  PANDUAN_PROMPTING,
  getChatSessionId,
  checkPromptDraft,
  generatePracticeQuiz,
  submitPracticeAnswer,
  requestPracticeHint,
  getPracticeSummary
} from '../lib/chatbotService'

// State widget
const isOpen = ref(false)
const isMaximized = ref(true)
const showTooltip = ref(true)
const activeTab = ref('chat') // 'chat' | 'latihan' | 'panduan'
const selectedKelas = ref('')
const kelasOptions = ['', 'Kelas 1', 'Kelas 2', 'Kelas 3', 'Kelas 4', 'Kelas 5', 'Kelas 6']

// State Latihan Soal (tanpa pilihan ganda: isian angka untuk Matematika, uraian untuk materi lain)
const QUIZ_STORAGE_KEY = 'prisma_defi_practice_quiz'
const quizMathTopics = [
  'Penjumlahan',
  'Pengurangan',
  'Perkalian',
  'Pembagian',
  'Operasi Hitung'
]
const quizMaterialTopics = [
  'Bahasa Indonesia',
  'IPA',
  'IPS',
  'IPAS',
  'Pancasila',
  'Bahasa Inggris',
  'Seni Budaya',
  'PJOK'
]
const quizTopicChips = [...quizMathTopics, ...quizMaterialTopics]
const quizTopik = ref('Perkalian')
const quizKelas = ref('Kelas 3')
const quizJumlah = ref(5)
const quizTingkat = ref('sedang')
const isGeneratingQuiz = ref(false)
const quizBlockedNotice = ref(null)
const quizNotFoundNotice = ref(null)
const activeQuiz = ref(null)
const quizAnswers = ref({})
const quizFeedback = ref({})
const quizSummary = ref({ total_soal: 0, selesai: 0, benar: 0 })

const persistQuizState = () => {
  try {
    if (!activeQuiz.value) {
      sessionStorage.removeItem(QUIZ_STORAGE_KEY)
      return
    }
    sessionStorage.setItem(QUIZ_STORAGE_KEY, JSON.stringify({
      activeQuiz: activeQuiz.value,
      quizAnswers: quizAnswers.value,
      quizFeedback: quizFeedback.value,
      quizSummary: quizSummary.value
    }))
  } catch {
    // ignore storage errors
  }
}

const restoreQuizState = () => {
  try {
    const raw = sessionStorage.getItem(QUIZ_STORAGE_KEY)
    if (!raw) return
    const saved = JSON.parse(raw)
    if (saved?.activeQuiz?.soal?.length) {
      activeQuiz.value = saved.activeQuiz
      quizAnswers.value = saved.quizAnswers || {}
      quizFeedback.value = saved.quizFeedback || {}
      quizSummary.value = saved.quizSummary || getPracticeSummary(saved.activeQuiz)
    }
  } catch {
    // ignore corrupted storage
  }
}
restoreQuizState()

// State Pemeriksa Pertanyaan (Tab Cara Bertanya)
const draftPrompt = ref('')
const draftCheckResult = ref(null)

const selectQuizTopicChip = (topic) => {
  quizTopik.value = topic
  quizBlockedNotice.value = null
  quizNotFoundNotice.value = null
}

const handleCreateQuiz = async () => {
  const cleanTopic = quizTopik.value.trim()
  if (!cleanTopic) return
  isGeneratingQuiz.value = true
  quizBlockedNotice.value = null
  quizNotFoundNotice.value = null
  try {
    const q = await generatePracticeQuiz({
      topik: cleanTopic,
      kelas: quizKelas.value,
      jumlah: Number(quizJumlah.value) || 5,
      tingkat: quizTingkat.value
    })
    if (q?.blocked) {
      quizBlockedNotice.value = q.refusal
      return
    }
    if (q?.notFound || !q?.soal?.length) {
      activeQuiz.value = null
      quizAnswers.value = {}
      quizFeedback.value = {}
      quizSummary.value = { total_soal: 0, selesai: 0, benar: 0 }
      quizNotFoundNotice.value = {
        catatan: q?.info?.catatan || `Topik "${cleanTopic}" belum ditemukan di bank materi PRISMA.`,
        saranTopik: q?.saranTopik || quizTopicChips
      }
      persistQuizState()
      return
    }
    activeQuiz.value = q
    quizAnswers.value = {}
    quizFeedback.value = {}
    quizSummary.value = getPracticeSummary(q)
    persistQuizState()
  } finally {
    isGeneratingQuiz.value = false
  }
}

const resetPracticeQuiz = () => {
  activeQuiz.value = null
  quizAnswers.value = {}
  quizFeedback.value = {}
  quizBlockedNotice.value = null
  quizNotFoundNotice.value = null
  quizSummary.value = { total_soal: 0, selesai: 0, benar: 0 }
  persistQuizState()
}

const handleCheckQuizAnswer = (nomor) => {
  if (!activeQuiz.value) return
  const ans = quizAnswers.value[nomor]
  if (!ans || !String(ans).trim()) {
    quizFeedback.value[nomor] = { status: 'kosong', jawaban: 'Isi jawabanmu dulu ya sebelum dicek.' }
    persistQuizState()
    return
  }
  const res = submitPracticeAnswer(activeQuiz.value, nomor, ans)
  quizFeedback.value[nomor] = res
  quizSummary.value = getPracticeSummary(activeQuiz.value)
  persistQuizState()
}

const handleQuizHint = (nomor) => {
  if (!activeQuiz.value) return
  quizFeedback.value[nomor] = requestPracticeHint(activeQuiz.value, nomor)
  persistQuizState()
}

const isQuestionDone = (nomor) => {
  const st = quizFeedback.value[nomor]?.status
  return st === 'benar' || st === 'dibahas' || st === 'sudah_selesai'
}

const handleCheckDraftPrompt = () => {
  draftCheckResult.value = checkPromptDraft(draftPrompt.value || '')
}

const isServerOnline = ref(false)
const isHostedWithoutBackend = ref(false)
const serverDetails = ref(null)
const isCheckingHealth = ref(false)
const isLoading = ref(false)
const isAutoSpeechEnabled = ref(false)
const currentlySpeakingId = ref(null)

const toggleMaximize = () => {
  isMaximized.value = !isMaximized.value
  scrollToBottom()
}

// Chat history
const messages = ref([
  {
    id: 'msg-welcome',
    sender: 'defi',
    text: 'Halo sahabat pintar PRISMA! Aku **Kak Defi**, teman belajarmu.\n\nKamu bisa tanya materi SD, berhitung matematika (misal: *"25 x 4 berapa?"*), latihan soal di tab sebelah, atau unggah foto soalmu.',
    timestamp: new Date(),
    sumber: 'system_greeting'
  }
])

// Input form
const inputText = ref('')
const selectedPhoto = ref(null)
const photoPreviewUrl = ref('')
const fileInputRef = ref(null)
const chatContainerRef = ref(null)

// Quick Chips (istilah konsisten: Materi, tanpa emoji dekoratif)
const quickChips = [
  { label: 'Materi Kelas 2 Materi 3', text: 'Materi Kelas 2 Materi 3' },
  { label: '24 x 5 berapa?', text: '24 x 5 berapa?' },
  { label: 'Apa itu ide pokok?', text: 'Apa itu ide pokok paragraf?' },
  { label: 'Apa itu fotosintesis?', text: 'Apa itu fotosintesis?' }
]

// Auto dismiss tooltip after 9 seconds
let tooltipTimer = null
onMounted(async () => {
  tooltipTimer = setTimeout(() => {
    showTooltip.value = false
  }, 9000)

  await checkHealth()
  // Cek berkala status server setiap 25 detik
  const healthInterval = setInterval(checkHealth, 25000)
  onUnmounted(() => {
    clearInterval(healthInterval)
    stopSpeech()
  })
})

const checkHealth = async () => {
  isCheckingHealth.value = true
  const res = await checkChatbotStatus()
  isServerOnline.value = res.isOnline
  isHostedWithoutBackend.value = Boolean(res.isHostedWithoutBackend)
  serverDetails.value = res.data || null
  isCheckingHealth.value = false
}

// Toggle widget open/close
const toggleChat = () => {
  isOpen.value = !isOpen.value
  showTooltip.value = false
  if (isOpen.value) {
    scrollToBottom()
  } else {
    stopSpeech()
    currentlySpeakingId.value = null
  }
}

const scrollToBottom = async () => {
  await nextTick()
  if (chatContainerRef.value) {
    chatContainerRef.value.scrollTop = chatContainerRef.value.scrollHeight
  }
}

// Reset Chat
const resetChat = () => {
  stopSpeech()
  currentlySpeakingId.value = null
  selectedPhoto.value = null
  photoPreviewUrl.value = ''
  messages.value = [
    {
      id: `msg-${Date.now()}`,
      sender: 'defi',
      text: 'Obrolan sudah disegarkan kembali! Ada soal matematika atau materi literasi yang mau kita pelajari bersama lagi? ✨',
      timestamp: new Date(),
      sumber: 'system_greeting'
    }
  ]
}

// Photo Upload Handler
const triggerFileInput = () => {
  if (fileInputRef.value) {
    fileInputRef.value.click()
  }
}

const onFileChange = (e) => {
  const file = e.target.files?.[0]
  if (!file) return

  // Validasi ukuran < 10 MB
  if (file.size > 10 * 1024 * 1024) {
    alert('Ukuran foto terlalu besar. Maksimal 10 MB ya sahabat!')
    return
  }

  selectedPhoto.value = file
  photoPreviewUrl.value = URL.createObjectURL(file)
}

const removeSelectedPhoto = () => {
  selectedPhoto.value = null
  if (photoPreviewUrl.value) {
    URL.revokeObjectURL(photoPreviewUrl.value)
    photoPreviewUrl.value = ''
  }
  if (fileInputRef.value) {
    fileInputRef.value.value = ''
  }
}

// Send Message
const handleSend = async () => {
  const text = inputText.value.trim()
  const photo = selectedPhoto.value

  if (!text && !photo) return
  if (isLoading.value) return

  const currentPhotoPreview = photoPreviewUrl.value

  // Push pesan siswa
  const userMsgId = `user-${Date.now()}`
  messages.value.push({
    id: userMsgId,
    sender: 'user',
    text: text || (photo ? 'Tolong jelaskan foto soal ini ya Kak Defi!' : ''),
    photoUrl: currentPhotoPreview,
    timestamp: new Date()
  })

  // Reset input
  inputText.value = ''
  selectedPhoto.value = null
  photoPreviewUrl.value = ''
  if (fileInputRef.value) fileInputRef.value.value = ''

  isLoading.value = true
  scrollToBottom()

  try {
    let result
    const sessionId = getChatSessionId()
    if (photo) {
      result = await sendChatPhoto({
        foto: photo,
        pertanyaan: text || 'Jelaskan soal pada gambar ini',
        kelas: selectedKelas.value,
        idSesi: sessionId
      })
    } else {
      result = await sendChatText({
        pertanyaan: text,
        kelas: selectedKelas.value,
        kategori: '',
        idSesi: sessionId
      })
    }

    const defiMsgId = `defi-${Date.now()}`
    messages.value.push({
      id: defiMsgId,
      sender: 'defi',
      text: result.jawaban,
      sumber: result.sumber,
      originalQuestion: text || (photo ? 'Jelaskan soal pada gambar ini' : ''),
      photoFile: photo || null,
      scaffolding: result.scaffolding || null,
      panduanPrompt: result.panduan_prompt || null,
      saranPertanyaan: result.metadata?.saran_pertanyaan || null,
      isFallback: result.status === 'error',
      timestamp: new Date()
    })

    // Auto speech bila diaktifkan pengguna
    if (isAutoSpeechEnabled.value) {
      speakMessage(defiMsgId, result.jawaban)
    }

  } catch (err) {
    messages.value.push({
      id: `defi-err-${Date.now()}`,
      sender: 'defi',
      text: 'Wah, Kak Defi sedikit kesulitan memproses pertanyaanmu. Coba ulangi sebentar lagi ya! Tetap semangat!',
      sumber: 'error',
      isFallback: true,
      timestamp: new Date()
    })
  } finally {
    isLoading.value = false
    scrollToBottom()
  }
}

const requestNextHint = async (msg) => {
  if ((!msg?.originalQuestion && !msg?.photoFile) || !msg?.scaffolding?.tingkat_berikutnya || isLoading.value) return
  const nextLevel = msg.scaffolding.tingkat_berikutnya
  isLoading.value = true
  scrollToBottom()
  try {
    const result = msg.photoFile
      ? await sendChatPhoto({
          foto: msg.photoFile,
          pertanyaan: msg.originalQuestion || 'Jelaskan soal pada gambar ini',
          kelas: selectedKelas.value,
          tingkatBantuan: nextLevel,
          idSesi: getChatSessionId()
        })
      : await sendChatText({
          pertanyaan: msg.originalQuestion,
          kelas: selectedKelas.value,
          kategori: '',
          tingkatBantuan: nextLevel,
          idSesi: getChatSessionId()
        })
    const defiMsgId = `defi-hint-${Date.now()}`
    messages.value.push({
      id: defiMsgId,
      sender: 'defi',
      text: result.jawaban,
      sumber: result.sumber,
      originalQuestion: msg.originalQuestion,
      photoFile: msg.photoFile || null,
      scaffolding: result.scaffolding || null,
      panduanPrompt: result.panduan_prompt || null,
      saranPertanyaan: result.metadata?.saran_pertanyaan || null,
      timestamp: new Date()
    })
    if (isAutoSpeechEnabled.value) {
      speakMessage(defiMsgId, result.jawaban)
    }
  } finally {
    isLoading.value = false
    scrollToBottom()
  }
}

const applyPromptExample = (exampleText) => {
  if (!exampleText) return
  inputText.value = exampleText
  activeTab.value = 'chat'
}

const sendChip = (chipText) => {
  inputText.value = chipText
  handleSend()
}

// Speech Audio Readout
const speakMessage = (msgId, text) => {
  if (currentlySpeakingId.value === msgId) {
    stopSpeech()
    currentlySpeakingId.value = null
    return
  }

  stopSpeech()
  currentlySpeakingId.value = msgId
  speakText(text, () => {
    currentlySpeakingId.value = null
  })
}

const toggleAutoSpeech = () => {
  isAutoSpeechEnabled.value = !isAutoSpeechEnabled.value
  if (!isAutoSpeechEnabled.value) {
    stopSpeech()
    currentlySpeakingId.value = null
  }
}

// Helper badge label ramah siswa (tanpa menampilkan detail teknis internal)
const getSourceBadge = (sumber) => {
  switch (sumber) {
    case 'kalkulator_matematika':
      return { label: 'Kalkulator Cepat', icon: Calculator, color: 'bg-emerald-50 text-emerald-700 border-emerald-200' }
    case 'lokal_csv':
      return { label: 'Materi PRISMA', icon: BookOpen, color: 'bg-teal-50 text-teal-700 border-teal-200' }
    case 'scaffolding_math':
    case 'scaffolding_offline':
      return { label: 'Petunjuk Belajar', icon: HelpCircle, color: 'bg-amber-50 text-amber-800 border-amber-200' }
    case 'guardrail':
      return { label: 'Pengingat Defi', icon: AlertCircle, color: 'bg-rose-50 text-rose-700 border-rose-200' }
    case 'gemini_vision':
    case 'gemini_ai':
      return { label: 'Kak Defi', icon: Sparkles, color: 'bg-indigo-50 text-indigo-700 border-indigo-200' }
    case 'system_greeting':
      return { label: 'Sapaan Defi', icon: Bot, color: 'bg-[#FFF8F0] text-[#1E7A6F] border-[#1E7A6F]/30' }
    default:
      return { label: 'Tips Bertanya', icon: HelpCircle, color: 'bg-[#FFF8F0] text-[#5B6474] border-[#8F8575]/25' }
  }
}

// Parser Markdown Ceria, Terstruktur & Super Ramah Anak SD
const formatMarkdown = (txt) => {
  if (!txt) return ''

  // Normalisasi teks padat satu baris agar otomatis terpecah jadi blok yang lega & mudah dibaca anak SD
  let normalized = String(txt)
    .replace(/\r\n/g, '\n')
    // Pisahkan header kunci jawaban / pembuka setelah "Yuk kita bahas bersama:"
    .replace(/(Yuk kita bahas bersama:)\s*/gi, '$1\n\n')
    // Pisahkan tiap "1️⃣ Soal 1:", "2️⃣ Soal 2:", dst. menjadi blok baru
    .replace(/\s*([1-9]️⃣\s*(?:Soal\s*\d+\s*:?)?)/g, '\n\n$1')
    .replace(/\s*(Soal\s+\d+\s*:)/gi, (match, g1, offset, full) => {
      const prev = full.slice(Math.max(0, offset - 5), offset)
      return /[1-9]️⃣/.test(prev) ? ` ${g1}` : `\n\n${g1}`
    })
    // Pisahkan "👉 Pembahasan:" / "Pembahasan:" menjadi baris baru di dalam kartu
    .replace(/\s*(👉\s*Pembahasan\s*:|Pembahasan\s*:)/gi, '\n$1')
    // Pisahkan langkah bernomor inline " 1. ... 2. ... 3. ..." menjadi baris baru
    .replace(/([.!?:])\s+(\d+\.\s+)(?=[A-Z])/g, '$1\n$2')
    // Rapikan spasi ganda & enter berlebih
    .replace(/\n{3,}/g, '\n\n')
    .trim()

  const formatInline = (str) => {
    return str
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/\*\*(.*?)\*\*/g, '<strong class="font-semibold text-[#1E7A6F]">$1</strong>')
      .replace(/\*(.*?)\*/g, '<em class="italic text-[#5B6474]">$1</em>')
      .replace(/`([^`]+)`/g, '<code class="px-1.5 py-0.5 rounded-lg bg-[#1E7A6F]/10 text-[#1E7A6F] font-semibold font-mono text-sm border border-[#1E7A6F]/20">$1</code>')
      // Sorot kalimat "Kunci jawaban yang benar adalah ..." secara lembut & jelas
      .replace(/(Kunci jawaban yang benar adalah[^.!?\n]*[.!?]?)/gi, '<span class="inline-block mt-1.5 px-2.5 py-1 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 font-semibold text-sm">$1</span>')
  }

  // Pecah teks menjadi blok-blok terpisah berdasarkan 2 enter
  const paragraphs = normalized.split(/\n\s*\n/)

  const htmlBlocks = paragraphs.map(para => {
    const p = para.trim()
    if (!p) return ''

    // A. Kartu Soal Terstruktur (mis. "1️⃣ Soal 1: ... \n👉 Pembahasan: ...")
    const soalMatch = p.match(/^(?:([1-9])️⃣\s*)?(?:Soal\s*(\d+)\s*:\s*)([\s\S]+)$/i)
    if (soalMatch && (soalMatch[1] || /^Soal\s*\d+\s*:/i.test(p))) {
      const num = soalMatch[2] || soalMatch[1] || ''
      const rest = soalMatch[3].trim()
      const parts = rest.split(/\n+(?=(?:👉\s*)?Pembahasan\s*:)/i)
      const bodySoal = (parts[0] || '').trim()
      const bodyPembahasan = parts.slice(1).join('\n').replace(/^(?:👉\s*)?Pembahasan\s*:\s*/i, '').trim()

      return `
        <div class="my-3 rounded-2xl bg-[#FFF8F0] border border-[#8F8575]/20 overflow-hidden shadow-2xs">
          <div class="px-3.5 py-2.5 flex items-start gap-2.5">
            <span class="w-7 h-7 rounded-full bg-[#1E7A6F] text-white font-['Baloo_2'] font-bold text-sm flex items-center justify-center shrink-0 mt-0.5">
              ${num}
            </span>
            <div class="min-w-0 flex-1 space-y-1">
              <p class="font-['Baloo_2'] font-bold text-sm text-[#1E7A6F] leading-none">Soal ${num}</p>
              <p class="text-sm sm:text-[15px] font-normal text-[#2B3445] leading-[1.65]">
                ${formatInline(bodySoal)}
              </p>
            </div>
          </div>
          ${bodyPembahasan ? `
            <div class="px-3.5 py-2.5 bg-white border-t border-[#8F8575]/15 space-y-1">
              <p class="text-xs font-bold text-[#2563EB]">Pembahasan</p>
              <div class="text-sm sm:text-[15px] font-normal text-[#2B3445] leading-[1.65]">
                ${formatInline(bodyPembahasan)}
              </div>
            </div>
          ` : ''}
        </div>
      `
    }

    // B. Kotak Kesimpulan Emas / Cerah (Kesimpulan: ...)
    if (/^(🎉\s*)?\*?\*?kesimpulan:?\*?\*?/i.test(p)) {
      const cleanBody = p.replace(/^(🎉\s*)?\*?\*?kesimpulan:?\*?\*?\s*:?/i, '').trim()
      return `
        <div class="my-3 p-3.5 sm:p-4 rounded-2xl bg-[#FFF8E6] border border-[#FFDE7A] text-[#2B3445]">
          <p class="font-['Baloo_2'] font-bold text-sm text-[#B45309] mb-1">Kesimpulan</p>
          <div class="text-sm sm:text-[15px] font-semibold text-[#1E7A6F] leading-[1.6]">
            ${formatInline(cleanBody)}
          </div>
        </div>
      `
    }

    // C. Kotak Tips / Judul Kunci Jawaban (dimulai dengan 💡 atau ✨ atau 📌)
    if (/^[💡✨📌]/.test(p)) {
      const cleanTitle = p.replace(/^[💡✨📌]\s*/, '').trim()
      return `
        <div class="my-2.5 px-3.5 py-2.5 rounded-2xl bg-[#E8F6F3] border border-[#7FD4C4]/60 text-[#165B53]">
          <div class="text-sm sm:text-[15px] font-semibold leading-[1.55]">
            ${formatInline(cleanTitle)}
          </div>
        </div>
      `
    }

    // D. Langkah-langkah Bernomor (1. ..., 2. ...)
    if (/^\d+\.\s+/.test(p) || p.includes('\n1. ') || p.includes('\n2. ')) {
      const lines = p.split('\n')
      const renderedLines = lines.map(line => {
        const stepMatch = line.trim().match(/^(\d+)\.\s+(.*)$/)
        if (stepMatch) {
          return `
            <div class="my-1.5 p-3 rounded-2xl bg-[#FFF8F0]/80 border border-[#8F8575]/20 flex items-start gap-2.5">
              <span class="w-6 h-6 rounded-full bg-[#1E7A6F] text-white flex items-center justify-center font-['Baloo_2'] font-bold text-xs shrink-0 mt-0.5">
                ${stepMatch[1]}
              </span>
              <div class="flex-1 font-normal text-sm sm:text-[15px] text-[#2B3445] leading-[1.6]">
                ${formatInline(stepMatch[2])}
              </div>
            </div>
          `
        }

        const bulletMatch = line.trim().match(/^[•\-*]\s+(.*)$/)
        if (bulletMatch) {
          return `
            <div class="flex items-start gap-2 pl-2 my-1 text-sm sm:text-[15px] text-[#2B3445] font-normal leading-[1.6]">
              <span class="text-[#1E7A6F] font-bold text-base leading-none mt-0.5">•</span>
              <div class="flex-1">${formatInline(bulletMatch[1])}</div>
            </div>
          `
        }

        if (line.trim()) {
          return `<p class="text-sm sm:text-[15px] font-normal text-[#2B3445] leading-[1.65] my-1">${formatInline(line)}</p>`
        }
        return ''
      }).join('')

      return `<div class="space-y-1 my-2">${renderedLines}</div>`
    }

    // E. Bullet list biasa (• ...)
    if (/^[•\-*]\s+/.test(p)) {
      const lines = p.split('\n')
      const renderedList = lines.map(line => {
        const item = line.trim().replace(/^[•\-*]\s+/, '')
        return `
          <div class="flex items-start gap-2 pl-1.5 my-1 text-sm sm:text-[15px] text-[#2B3445] font-normal leading-[1.6]">
            <span class="text-[#1E7A6F] font-bold text-base leading-none mt-0.5">•</span>
            <div class="flex-1">${formatInline(item)}</div>
          </div>
        `
      }).join('')
      return `<div class="my-2">${renderedList}</div>`
    }

    // F. Paragraf Biasa (selalu tinta gelap #2B3445 yang nyaman dibaca, tidak ikut berubah jadi tebal hijau)
    return `
      <p class="text-sm sm:text-[15px] font-normal text-[#2B3445] leading-[1.68] my-1.5">
        ${formatInline(p)}
      </p>
    `
  })

  return htmlBlocks.join('')
}
</script>

<template>
  <div class="fixed bottom-4 right-4 sm:bottom-6 sm:right-6 z-50 font-sans">
    
    <!-- ==================== FLOATING TOOLTIP (MENYAPA SISWA) ==================== -->
    <div
      v-if="!isOpen && showTooltip"
      class="absolute bottom-22 right-0 mb-1 w-64 p-3.5 bg-white rounded-2xl shadow-lg border border-[#8F8575]/25 text-left transition-all duration-300"
    >
      <div class="flex items-start gap-2.5">
        <div class="w-8 h-8 rounded-xl bg-[#FFF8F0] border border-[#1E7A6F]/20 flex items-center justify-center shrink-0 text-[#1E7A6F]">
          <Bot class="w-4.5 h-4.5" />
        </div>
        <div class="flex-1 min-w-0">
          <p class="font-['Baloo_2'] text-sm font-bold text-[#1E7A6F] leading-tight">
            Tanya Kak Defi yuk!
          </p>
          <p class="text-xs text-[#5B6474] mt-0.5 leading-snug">
            Hitung cepat, tanya materi SD, latihan soal, atau kirim foto soal.
          </p>
        </div>
        <button
          @click.stop="showTooltip = false"
          class="text-[#8F8575] hover:text-[#2B3445] p-0.5 rounded-md cursor-pointer"
          title="Tutup sapaan"
          aria-label="Tutup sapaan"
        >
          <X class="w-3.5 h-3.5" />
        </button>
      </div>
      <!-- Segitiga penunjuk tooltip ke arah tombol -->
      <div class="absolute -bottom-1.5 right-6 w-3 h-3 bg-white border-r border-b border-[#8F8575]/25 rotate-45"></div>
    </div>

    <!-- ==================== TOMBOL UTAMA CHATBOT (COLLAPSED) ==================== -->
    <button
      v-if="!isOpen"
      type="button"
      @click="toggleChat"
      class="group relative w-16 h-16 sm:w-[72px] sm:h-[72px] rounded-full bg-[#1E7A6F] hover:bg-[#23897D] text-white border-[3px] border-white shadow-[0_5px_0_#134E47,0_12px_24px_rgba(30,122,111,0.28)] hover:-translate-y-0.5 active:translate-y-0.5 active:shadow-[0_2px_0_#134E47] transition-all duration-150 flex items-center justify-center focus:outline-none focus:ring-4 focus:ring-[#7FD4C4]/60 cursor-pointer"
      aria-label="Buka Chatbot Kak Defi"
    >
      <!-- Defi Mascot Icon (proporsional, ceria, ramah anak) -->
      <svg class="w-10 h-10 sm:w-12 sm:h-12 group-hover:scale-105 transition-transform duration-200" viewBox="0 0 40 40" fill="none" aria-hidden="true">
        <!-- Antena -->
        <line x1="20" y1="4.5" x2="20" y2="10" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" />
        <circle cx="20" cy="4.2" r="2.7" fill="#FFDE7A" stroke="#FFFFFF" stroke-width="1.2" />
        <!-- Telinga samping / headphone kecil -->
        <rect x="4" y="17.5" width="4.5" height="9" rx="2.25" fill="#7FD4C4" />
        <rect x="31.5" y="17.5" width="4.5" height="9" rx="2.25" fill="#7FD4C4" />
        <!-- Kepala bulat -->
        <rect x="7.5" y="9.5" width="25" height="23" rx="11" fill="#FFFFFF" />
        <!-- Layar wajah -->
        <rect x="10" y="12.5" width="20" height="17" rx="8.5" fill="#1E7A6F" />
        <!-- Mata ramah menghadap depan -->
        <circle cx="15.5" cy="19.5" r="2.9" fill="#FFFFFF" />
        <circle cx="16" cy="19.5" r="1.4" fill="#1E7A6F" />
        <circle cx="16.6" cy="18.8" r="0.6" fill="#FFFFFF" />
        <circle cx="24.5" cy="19.5" r="2.9" fill="#FFFFFF" />
        <circle cx="24" cy="19.5" r="1.4" fill="#1E7A6F" />
        <circle cx="24.6" cy="18.8" r="0.6" fill="#FFFFFF" />
        <!-- Pipi merona -->
        <ellipse cx="12.6" cy="23.4" rx="1.6" ry="0.95" fill="#FFB899" />
        <ellipse cx="27.4" cy="23.4" rx="1.6" ry="0.95" fill="#FFB899" />
        <!-- Senyum ceria -->
        <path d="M16 24.4 Q20 27.6 24 24.4" stroke="#FFDE7A" stroke-width="2.2" stroke-linecap="round" fill="none" />
      </svg>

      <!-- Titik status online di tepi luar kanan bawah (tidak menabrak wajah robot) -->
      <span
        class="absolute bottom-0.5 right-0.5 w-3.5 h-3.5 rounded-full bg-emerald-400 border-2 border-white shadow-xs"
        title="Kak Defi Siap Membantu"
        aria-hidden="true"
      ></span>
    </button>

    <!-- ==================== JENDELA CHAT LENGKAP (EXPANDED) ==================== -->
    <div
      v-else
      class="fixed inset-x-2 bottom-2 sm:inset-auto sm:right-6 sm:bottom-6 bg-[#FFF8F0] rounded-3xl shadow-2xl border-2 border-[#1E7A6F]/30 flex flex-col overflow-hidden transition-all duration-300 animate-in fade-in zoom-in-95 z-50"
      :class="[
        isMaximized
          ? 'w-[calc(100vw-1rem)] sm:w-[680px] md:w-[780px] lg:w-[860px] h-[92vh] max-h-[95vh]'
          : 'w-[calc(100vw-1rem)] sm:w-[480px] md:w-[540px] lg:w-[560px] h-[86vh] sm:h-[680px] md:h-[730px] max-h-[92vh]'
      ]"
    >
      
      <!-- Garis spektrum PRISMA di tepi paling atas -->
      <div class="h-1 w-full prisma-spectrum-bar shrink-0"></div>

      <!-- HEADER JENDELA CHAT -->
      <header class="bg-[#1E7A6F] text-white px-4 py-3 sm:px-5 sm:py-3.5 flex items-center justify-between gap-3 shrink-0">
        <!-- Profil Kak Defi -->
        <div class="flex items-center gap-3 flex-1 min-w-0">
          <div class="relative w-11 h-11 sm:w-12 sm:h-12 rounded-2xl bg-[#165B53] flex items-center justify-center border border-white/20 shrink-0">
            <svg class="w-9 h-9 sm:w-10 sm:h-10" viewBox="0 0 40 40" fill="none" aria-hidden="true">
              <line x1="20" y1="4.5" x2="20" y2="10" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" />
              <circle cx="20" cy="4.2" r="2.7" fill="#FFDE7A" stroke="#FFFFFF" stroke-width="1.2" />
              <rect x="4" y="17.5" width="4.5" height="9" rx="2.25" fill="#7FD4C4" />
              <rect x="31.5" y="17.5" width="4.5" height="9" rx="2.25" fill="#7FD4C4" />
              <rect x="7.5" y="9.5" width="25" height="23" rx="11" fill="#FFFFFF" />
              <rect x="10" y="12.5" width="20" height="17" rx="8.5" fill="#1E7A6F" />
              <circle cx="15.5" cy="19.5" r="2.9" fill="#FFFFFF" />
              <circle cx="16" cy="19.5" r="1.4" fill="#1E7A6F" />
              <circle cx="16.6" cy="18.8" r="0.6" fill="#FFFFFF" />
              <circle cx="24.5" cy="19.5" r="2.9" fill="#FFFFFF" />
              <circle cx="24" cy="19.5" r="1.4" fill="#1E7A6F" />
              <circle cx="24.6" cy="18.8" r="0.6" fill="#FFFFFF" />
              <ellipse cx="12.6" cy="23.4" rx="1.6" ry="0.95" fill="#FFB899" />
              <ellipse cx="27.4" cy="23.4" rx="1.6" ry="0.95" fill="#FFB899" />
              <path d="M16 24.4 Q20 27.6 24 24.4" stroke="#FFDE7A" stroke-width="2.2" stroke-linecap="round" fill="none" />
            </svg>
          </div>
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <h2 class="font-['Baloo_2'] font-bold text-lg sm:text-xl leading-tight text-white truncate">
                Kak Defi
              </h2>
              <span class="text-xs font-semibold px-2 py-0.5 rounded-full bg-[#FFDE7A] text-[#2B3445] leading-none shrink-0">
                SD
              </span>
            </div>
            <div class="flex items-center gap-1.5 text-xs text-white/85 leading-tight mt-0.5 truncate">
              <span class="w-2 h-2 rounded-full bg-emerald-400 shrink-0" aria-hidden="true"></span>
              <span class="truncate">Siap Membantu • Teman Belajar PRISMA</span>
            </div>
          </div>
        </div>

        <!-- Tombol Aksi Header -->
        <div class="flex items-center gap-1.5 shrink-0">
          <!-- Tombol Auto-Voice (Membaca Jawaban) -->
          <button
            type="button"
            @click="toggleAutoSpeech"
            class="p-2 sm:p-2.5 rounded-xl transition cursor-pointer"
            :class="isAutoSpeechEnabled ? 'bg-[#FFDE7A] text-[#2B3445]' : 'bg-white/10 text-white hover:bg-white/20'"
            :title="isAutoSpeechEnabled ? 'Suara Narasi Otomatis Aktif' : 'Aktifkan Suara Narasi Otomatis (Ramah Siswa)'"
          >
            <Volume2 v-if="isAutoSpeechEnabled" class="w-4.5 h-4.5" />
            <VolumeX v-else class="w-4.5 h-4.5 opacity-75" />
          </button>

          <!-- Tombol Tutup -->
          <button
            type="button"
            @click="toggleChat"
            class="p-2 sm:p-2.5 rounded-xl bg-white/10 text-white hover:bg-white/20 transition cursor-pointer"
            title="Tutup Chat"
          >
            <X class="w-4.5 h-4.5" />
          </button>
        </div>
      </header>

      <!-- BAR NAVIGASI 3 TAB: TANYA DEFI / LATIHAN SOAL / CARA BERTANYA -->
      <nav class="bg-white border-b border-[#8F8575]/20 px-3 py-2 flex items-center gap-1.5 shrink-0" aria-label="Menu Defi">
        <button
          type="button"
          @click="activeTab = 'chat'"
          class="flex-1 py-2 px-2.5 rounded-xl text-xs font-bold inline-flex items-center justify-center gap-1.5 transition cursor-pointer"
          :class="activeTab === 'chat' ? 'bg-[#1E7A6F] text-white shadow-2xs' : 'text-[#5B6474] hover:bg-[#FFF8F0]'"
        >
          <MessageCircle class="w-3.5 h-3.5 shrink-0" />
          <span class="truncate">Tanya Defi</span>
        </button>
        <button
          type="button"
          @click="activeTab = 'latihan'"
          class="flex-1 py-2 px-2.5 rounded-xl text-xs font-bold inline-flex items-center justify-center gap-1.5 transition cursor-pointer"
          :class="activeTab === 'latihan' ? 'bg-[#2563EB] text-white shadow-2xs' : 'text-[#5B6474] hover:bg-[#FFF8F0]'"
        >
          <BookOpen class="w-3.5 h-3.5 shrink-0" />
          <span class="truncate">Latihan Soal</span>
        </button>
        <button
          type="button"
          @click="activeTab = 'panduan'"
          class="flex-1 py-2 px-2.5 rounded-xl text-xs font-bold inline-flex items-center justify-center gap-1.5 transition cursor-pointer"
          :class="activeTab === 'panduan' ? 'bg-[#D97706] text-white shadow-2xs' : 'text-[#5B6474] hover:bg-[#FFF8F0]'"
        >
          <HelpCircle class="w-3.5 h-3.5 shrink-0" />
          <span class="truncate">Cara Bertanya</span>
        </button>
      </nav>

      <!-- PENGATURAN CEPAT KELAS (KHUSUS TAB CHAT) -->
      <div
        v-if="activeTab === 'chat'"
        class="bg-[#FFF8F0] border-b border-[#8F8575]/15 px-3.5 sm:px-5 py-2 flex items-center justify-between gap-3 shrink-0"
      >
        <div class="inline-flex items-center gap-2 bg-white border border-[#8F8575]/25 rounded-xl px-2.5 py-1.5">
          <label for="defi-kelas-select" class="text-xs font-semibold text-[#5B6474] whitespace-nowrap">Kelas</label>
          <select
            id="defi-kelas-select"
            v-model="selectedKelas"
            class="text-xs font-bold text-[#2B3445] bg-transparent pr-1 focus:outline-none cursor-pointer"
          >
            <option v-for="k in kelasOptions" :key="k || 'all'" :value="k">
              {{ k || 'Semua Kelas' }}
            </option>
          </select>
        </div>
        <span class="text-xs text-[#5B6474] truncate">
          Soal & foto dibimbing bertahap
        </span>
      </div>

      <!-- TAB 2: LATIHAN SOAL (ISIAN & URAIAN + PETUNJUK BERTAHAP, TANPA PILIHAN GANDA) -->
      <div
        v-if="activeTab === 'latihan'"
        class="flex-1 overflow-y-auto overflow-x-hidden p-4 sm:p-5 space-y-4 bg-[#FFF8F0]/60"
      >
        <form @submit.prevent="handleCreateQuiz" class="bg-white rounded-2xl border border-[#8F8575]/20 p-4 space-y-3.5">
          <div class="space-y-1">
            <h3 class="font-['Baloo_2'] font-bold text-base text-[#2B3445]">Latihan Soal Mandiri</h3>
            <p class="text-xs text-[#5B6474] leading-relaxed">
              Semua soal berbentuk <strong>isian angka</strong> (Matematika) atau <strong>uraian singkat</strong> (materi lain), tanpa pilihan ganda. Jika belum tepat, Defi memberi petunjuk bertahap dulu.
            </p>
          </div>

          <div class="space-y-2.5" role="radiogroup" aria-label="Pilih Topik Latihan">
            <div class="space-y-1.5">
              <p class="text-xs font-semibold text-[#2B3445]">Matematika <span class="font-normal text-[#5B6474]">(Isian Angka)</span></p>
              <div class="flex flex-wrap gap-1.5">
                <button
                  v-for="chip in quizMathTopics"
                  :key="chip"
                  type="button"
                  role="radio"
                  :aria-checked="quizTopik.toLowerCase() === chip.toLowerCase()"
                  @click="selectQuizTopicChip(chip)"
                  class="px-3 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer"
                  :class="quizTopik.toLowerCase() === chip.toLowerCase()
                    ? 'bg-[#1E7A6F] border-[#1E7A6F] text-white shadow-2xs'
                    : 'bg-[#FFF8F0] border-[#8F8575]/25 text-[#2B3445] hover:border-[#1E7A6F]'"
                >
                  {{ chip }}
                </button>
              </div>
            </div>
            <div class="space-y-1.5">
              <p class="text-xs font-semibold text-[#2B3445]">Materi Lain <span class="font-normal text-[#5B6474]">(Uraian Singkat)</span></p>
              <div class="flex flex-wrap gap-1.5">
                <button
                  v-for="chip in quizMaterialTopics"
                  :key="chip"
                  type="button"
                  role="radio"
                  :aria-checked="quizTopik.toLowerCase() === chip.toLowerCase()"
                  @click="selectQuizTopicChip(chip)"
                  class="px-3 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer"
                  :class="quizTopik.toLowerCase() === chip.toLowerCase()
                    ? 'bg-[#1E7A6F] border-[#1E7A6F] text-white shadow-2xs'
                    : 'bg-[#FFF8F0] border-[#8F8575]/25 text-[#2B3445] hover:border-[#1E7A6F]'"
                >
                  {{ chip }}
                </button>
              </div>
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div>
              <label for="quiz-kelas-select" class="block text-xs font-semibold text-[#2B3445] mb-1">Kelas</label>
              <select id="quiz-kelas-select" v-model="quizKelas" class="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] border border-[#8F8575]/30 text-xs font-medium text-[#2B3445]">
                <option v-for="k in kelasOptions.slice(1)" :key="k" :value="k">{{ k }}</option>
              </select>
            </div>
            <div>
              <label for="quiz-jumlah-select" class="block text-xs font-semibold text-[#2B3445] mb-1">Jumlah Soal</label>
              <select id="quiz-jumlah-select" v-model.number="quizJumlah" class="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] border border-[#8F8575]/30 text-xs font-medium text-[#2B3445]">
                <option :value="3">3 Soal</option>
                <option :value="5">5 Soal</option>
                <option :value="8">8 Soal</option>
                <option :value="10">10 Soal</option>
              </select>
            </div>
            <div>
              <label for="quiz-tingkat-select" class="block text-xs font-semibold text-[#2B3445] mb-1">Tingkat</label>
              <select id="quiz-tingkat-select" v-model="quizTingkat" class="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] border border-[#8F8575]/30 text-xs font-medium text-[#2B3445]">
                <option value="mudah">Mudah</option>
                <option value="sedang">Sedang</option>
                <option value="sulit">Sulit</option>
              </select>
            </div>
          </div>

          <button
            type="submit"
            :disabled="!quizTopik.trim() || isGeneratingQuiz"
            class="w-full py-2.5 px-4 rounded-xl bg-[#1E7A6F] hover:bg-[#165B53] text-white text-xs sm:text-sm font-bold transition cursor-pointer disabled:opacity-50"
          >
            {{ isGeneratingQuiz ? 'Menyiapkan Soal...' : 'Buat Soal Latihan' }}
          </button>
        </form>

        <!-- Pemberitahuan Guardrail Bila Topik Di Luar Pelajaran SD -->
        <div
          v-if="quizBlockedNotice"
          class="bg-rose-50 rounded-2xl border border-rose-200 p-4 space-y-2.5 text-xs text-rose-900"
        >
          <div class="flex items-start gap-2">
            <AlertCircle class="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
            <p class="leading-relaxed">{{ quizBlockedNotice.jawaban }}</p>
          </div>
          <div v-if="quizBlockedNotice.metadata?.saran_pertanyaan?.length" class="flex flex-wrap gap-1.5 pl-6">
            <button
              v-for="saran in quizTopicChips.slice(0, 4)"
              :key="saran"
              type="button"
              @click="selectQuizTopicChip(saran); handleCreateQuiz()"
              class="px-2.5 py-1 rounded-lg bg-white border border-rose-200 text-rose-800 font-semibold hover:bg-rose-100 cursor-pointer"
            >
              Coba: {{ saran }}
            </button>
          </div>
        </div>

        <!-- Pemberitahuan Bila Topik Tidak Ditemukan (tanpa soal acak di luar topik) -->
        <div
          v-if="quizNotFoundNotice"
          class="bg-amber-50 rounded-2xl border border-amber-200 p-4 space-y-2.5 text-xs text-amber-900"
        >
          <div class="flex items-start gap-2">
            <AlertCircle class="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <p class="leading-relaxed">{{ quizNotFoundNotice.catatan }}</p>
          </div>
          <div v-if="quizNotFoundNotice.saranTopik?.length" class="flex flex-wrap gap-1.5 pl-6">
            <button
              v-for="saran in quizNotFoundNotice.saranTopik"
              :key="saran"
              type="button"
              @click="selectQuizTopicChip(saran); handleCreateQuiz()"
              class="px-2.5 py-1 rounded-lg bg-white border border-amber-200 text-amber-900 font-semibold hover:bg-amber-100 cursor-pointer"
            >
              {{ saran }}
            </button>
          </div>
        </div>

        <!-- Daftar Soal Latihan Aktif -->
        <div v-if="activeQuiz" class="space-y-3">
          <div class="bg-white rounded-2xl border border-[#8F8575]/20 p-3.5 space-y-2.5">
            <div class="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-[#2B3445]">
              <span>
                Latihan: {{ activeQuiz.info.topik }} ({{ activeQuiz.info.kelas }} • {{ activeQuiz.info.bentuk === 'isian' ? 'Isian Angka' : 'Uraian Singkat' }})
              </span>
              <span class="text-[#1E7A6F]">Benar {{ quizSummary.benar }}/{{ quizSummary.total_soal }}</span>
            </div>
            <div class="w-full h-2.5 rounded-full bg-[#FFF8F0] overflow-hidden border border-[#8F8575]/15">
              <div
                class="h-full prisma-spectrum-bar transition-all duration-300"
                :style="{ width: `${quizSummary.total_soal ? (quizSummary.selesai / quizSummary.total_soal) * 100 : 0}%` }"
              ></div>
            </div>
            <div
              v-if="activeQuiz.info.catatan"
              class="flex items-start gap-2 p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 leading-relaxed"
            >
              <AlertCircle class="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <span>{{ activeQuiz.info.catatan }}</span>
            </div>
          </div>

          <div
            v-for="soal in activeQuiz.soal"
            :key="`${activeQuiz.id_kuis}-${soal.nomor}`"
            class="bg-white rounded-2xl border border-[#8F8575]/20 p-4 space-y-3"
          >
            <div class="flex items-start gap-2.5">
              <span class="w-7 h-7 rounded-full bg-[#1E7A6F] text-white font-['Baloo_2'] font-bold text-sm flex items-center justify-center shrink-0 mt-0.5">
                {{ soal.nomor }}
              </span>
              <div class="min-w-0 flex-1 space-y-1">
                <p class="text-sm sm:text-[15px] font-semibold text-[#2B3445] leading-snug">
                  {{ soal.pertanyaan }}
                </p>
                <span class="inline-block text-xs font-medium text-[#5B6474]">
                  {{ soal.tipe === 'uraian' ? 'Jawab dengan kalimatmu sendiri' : 'Ketik jawaban angka lalu tekan Enter atau Cek Jawaban' }}
                </span>
              </div>
            </div>

            <!-- Input Jawaban (tanpa pilihan ganda: hanya uraian atau isian angka) -->
            <textarea
              v-if="soal.tipe === 'uraian'"
              :id="`quiz-answer-${soal.nomor}`"
              v-model="quizAnswers[soal.nomor]"
              :disabled="isQuestionDone(soal.nomor)"
              rows="2"
              placeholder="Tulis jawabanmu di sini..."
              class="w-full px-3 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#8F8575]/30 text-xs sm:text-sm text-[#2B3445] disabled:opacity-70"
            ></textarea>
            <input
              v-else
              :id="`quiz-answer-${soal.nomor}`"
              v-model="quizAnswers[soal.nomor]"
              :disabled="isQuestionDone(soal.nomor)"
              type="text"
              inputmode="numeric"
              placeholder="Tulis jawaban angka di sini..."
              @keydown.enter.prevent="handleCheckQuizAnswer(soal.nomor)"
              class="w-full px-3 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#8F8575]/30 text-sm font-semibold text-[#2B3445] disabled:opacity-70"
            />

            <div class="flex flex-wrap items-center gap-2">
              <button
                type="button"
                :disabled="isQuestionDone(soal.nomor)"
                @click="handleCheckQuizAnswer(soal.nomor)"
                class="px-3.5 py-2 rounded-xl bg-[#1E7A6F] text-white text-xs font-bold hover:bg-[#165B53] transition cursor-pointer disabled:opacity-40 inline-flex items-center gap-1.5"
              >
                <CheckCircle2 class="w-3.5 h-3.5" />
                <span>Cek Jawaban</span>
              </button>
              <button
                type="button"
                :disabled="isQuestionDone(soal.nomor)"
                @click="handleQuizHint(soal.nomor)"
                class="px-3.5 py-2 rounded-xl bg-[#FFDE7A] text-[#2B3445] text-xs font-bold hover:bg-[#F5CE5E] transition cursor-pointer disabled:opacity-40 inline-flex items-center gap-1.5"
              >
                <HelpCircle class="w-3.5 h-3.5" />
                <span>Petunjuk</span>
              </button>
            </div>

            <div
              v-if="quizFeedback[soal.nomor]"
              class="p-3 rounded-xl text-xs leading-relaxed border flex items-start gap-2"
              :class="{
                'bg-emerald-50 border-emerald-200 text-emerald-900': quizFeedback[soal.nomor].status === 'benar',
                'bg-amber-50 border-amber-200 text-amber-900': quizFeedback[soal.nomor].status === 'coba_lagi' || quizFeedback[soal.nomor].status === 'kosong',
                'bg-sky-50 border-sky-200 text-sky-900': quizFeedback[soal.nomor].status === 'petunjuk' || quizFeedback[soal.nomor].status === 'dibahas' || quizFeedback[soal.nomor].status === 'sudah_selesai'
              }"
            >
              <CheckCircle2 v-if="quizFeedback[soal.nomor].status === 'benar'" class="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
              <AlertCircle v-else-if="quizFeedback[soal.nomor].status === 'coba_lagi' || quizFeedback[soal.nomor].status === 'kosong'" class="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <HelpCircle v-else class="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
              <div class="min-w-0 flex-1 space-y-1">
                <p>{{ quizFeedback[soal.nomor].jawaban }}</p>
                <p v-if="quizFeedback[soal.nomor].sisa_kesempatan !== undefined" class="font-semibold">
                  Sisa kesempatan sebelum pembahasan: {{ quizFeedback[soal.nomor].sisa_kesempatan }}
                </p>
              </div>
            </div>
          </div>

          <div
            v-if="quizSummary.total_soal > 0 && quizSummary.selesai === quizSummary.total_soal"
            class="p-4 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs sm:text-sm font-bold text-center space-y-3"
          >
            <p>
              Hebat! Kamu menyelesaikan semua soal dengan {{ quizSummary.benar }} jawaban benar dari {{ quizSummary.total_soal }} soal.
            </p>
            <div class="flex flex-wrap items-center justify-center gap-2">
              <button
                type="button"
                @click="handleCreateQuiz"
                class="px-4 py-2 rounded-xl bg-[#1E7A6F] hover:bg-[#165B53] text-white text-xs font-bold cursor-pointer transition"
              >
                Latihan Lagi
              </button>
              <button
                type="button"
                @click="resetPracticeQuiz"
                class="px-4 py-2 rounded-xl bg-white border border-emerald-300 text-emerald-800 text-xs font-bold hover:bg-emerald-100 cursor-pointer transition"
              >
                Ganti Topik
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- TAB 3: PANDUAN CARA BERTANYA (RUMUS TANYA + PEMERIKSA) -->
      <div
        v-else-if="activeTab === 'panduan'"
        class="flex-1 overflow-y-auto overflow-x-hidden p-4 sm:p-5 space-y-4 bg-[#FFF8F0]/60"
      >
        <div class="bg-white rounded-2xl border border-[#8F8575]/20 p-4 space-y-3">
          <h3 class="font-['Baloo_2'] font-bold text-base sm:text-lg text-[#1E7A6F]">
            {{ PANDUAN_PROMPTING.judul }}
          </h3>
          <p class="text-xs text-[#5B6474] leading-relaxed">
            {{ PANDUAN_PROMPTING.ringkas }}
          </p>
          <div class="space-y-1.5">
            <div
              v-for="(item, idx) in PANDUAN_PROMPTING.rumus_tanya"
              :key="idx"
              class="flex items-start gap-2.5 bg-[#FFF8F0] rounded-xl border border-[#8F8575]/15 px-3 py-2 text-xs"
            >
              <span class="w-6 h-6 rounded-lg bg-[#1E7A6F] text-white font-bold flex items-center justify-center shrink-0">
                {{ item.huruf }}
              </span>
              <div class="min-w-0">
                <p class="font-bold text-[#2B3445]">{{ item.arti }}</p>
                <p class="text-[#5B6474]">{{ item.contoh }}</p>
              </div>
            </div>
          </div>
        </div>

        <div class="bg-white rounded-2xl border border-[#8F8575]/20 p-4 space-y-2.5">
          <h4 class="text-xs font-bold text-[#2B3445]">Contoh Pertanyaan</h4>
          <div v-for="(c, idx) in PANDUAN_PROMPTING.contoh" :key="idx" class="space-y-1.5 text-xs">
            <div class="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-900">
              <span class="font-bold">Kurang tepat:</span> {{ c.kurang_tepat }}
            </div>
            <button
              type="button"
              @click="applyPromptExample(c.lebih_tepat)"
              class="w-full text-left p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 hover:bg-emerald-100 transition cursor-pointer"
            >
              <span class="font-bold">Lebih tepat (klik untuk pakai):</span> {{ c.lebih_tepat }}
            </button>
          </div>
        </div>

        <div class="bg-white rounded-2xl border border-[#8F8575]/20 p-4 space-y-2.5">
          <h4 class="text-xs font-bold text-[#2B3445]">Cek Pertanyaanmu Sebelum Dikirim</h4>
          <textarea
            v-model="draftPrompt"
            rows="2"
            placeholder="Tempel soal atau tulis pertanyaanmu di sini..."
            class="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] border border-[#8F8575]/30 text-xs sm:text-sm text-[#2B3445]"
          ></textarea>
          <button
            type="button"
            @click="handleCheckDraftPrompt"
            class="px-4 py-2 rounded-xl bg-[#D97706] hover:bg-[#B45309] text-white text-xs font-bold transition cursor-pointer"
          >
            Periksa Pertanyaan
          </button>
          <div
            v-if="draftCheckResult"
            class="p-3 rounded-xl text-xs leading-relaxed border"
            :class="draftCheckResult.perlu_perbaikan ? 'bg-amber-50 border-amber-200 text-amber-900' : 'bg-emerald-50 border-emerald-200 text-emerald-900'"
          >
            <p>{{ draftCheckResult.perlu_perbaikan ? draftCheckResult.tips : 'Pertanyaanmu sudah jelas. Defi pasti lebih mudah membantumu!' }}</p>
            <button
              v-if="draftCheckResult.contoh_perbaikan"
              type="button"
              @click="applyPromptExample(draftCheckResult.contoh_perbaikan)"
              class="mt-1.5 font-bold text-[#1E7A6F] hover:underline cursor-pointer"
            >
              Pakai contoh: "{{ draftCheckResult.contoh_perbaikan }}"
            </button>
          </div>
        </div>
      </div>

      <!-- AREA DAFTAR PESAN (CHAT BODY) -->
      <div
        v-else
        ref="chatContainerRef"
        class="flex-1 overflow-y-auto overflow-x-hidden p-3.5 sm:p-6 space-y-4 sm:space-y-5 bg-gradient-to-b from-[#FFF8F0] via-white to-[#FFF8F0]/50"
      >
        
        <!-- Render Tiap Pesan -->
        <div
          v-for="msg in messages"
          :key="msg.id"
          class="flex flex-col w-full min-w-0"
          :class="msg.sender === 'user' ? 'items-end' : 'items-start'"
        >
          <!-- Bubble Pesan Siswa -->
          <div
            v-if="msg.sender === 'user'"
            class="max-w-[85%] bg-gradient-to-br from-[#1E7A6F] to-[#165B53] text-white p-3.5 sm:p-5 rounded-3xl rounded-br-xs shadow-sm space-y-2.5 break-words"
          >
            <!-- Lampiran Foto jika ada -->
            <div v-if="msg.photoUrl" class="rounded-2xl overflow-hidden border-2 border-white/30 max-h-56 bg-black/10">
              <img :src="msg.photoUrl" alt="Foto soal siswa" class="w-full h-auto object-cover" />
            </div>
            <p class="text-sm sm:text-lg font-medium leading-relaxed whitespace-pre-wrap break-words">
              {{ msg.text }}
            </p>
          </div>

          <!-- Bubble Pesan Kak Defi -->
          <div
            v-else
            class="w-full max-w-full sm:max-w-[92%] flex items-start gap-2.5 sm:gap-3 min-w-0"
          >
            <!-- Defi Avatar Bubble (maskot konsisten dengan header & launcher) -->
            <div class="w-9 h-9 sm:w-11 sm:h-11 rounded-2xl bg-[#1E7A6F] flex items-center justify-center shrink-0 border-2 border-white shadow-xs mt-1">
              <svg class="w-7 h-7 sm:w-8.5 sm:h-8.5" viewBox="0 0 40 40" fill="none" aria-hidden="true">
                <line x1="20" y1="4.5" x2="20" y2="10" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" />
                <circle cx="20" cy="4.2" r="2.7" fill="#FFDE7A" stroke="#FFFFFF" stroke-width="1.2" />
                <rect x="4" y="17.5" width="4.5" height="9" rx="2.25" fill="#7FD4C4" />
                <rect x="31.5" y="17.5" width="4.5" height="9" rx="2.25" fill="#7FD4C4" />
                <rect x="7.5" y="9.5" width="25" height="23" rx="11" fill="#FFFFFF" />
                <rect x="10" y="12.5" width="20" height="17" rx="8.5" fill="#1E7A6F" />
                <circle cx="15.5" cy="19.5" r="2.9" fill="#FFFFFF" />
                <circle cx="16" cy="19.5" r="1.4" fill="#1E7A6F" />
                <circle cx="24.5" cy="19.5" r="2.9" fill="#FFFFFF" />
                <circle cx="24" cy="19.5" r="1.4" fill="#1E7A6F" />
                <ellipse cx="12.6" cy="23.4" rx="1.6" ry="0.95" fill="#FFB899" />
                <ellipse cx="27.4" cy="23.4" rx="1.6" ry="0.95" fill="#FFB899" />
                <path d="M16 24.4 Q20 27.6 24 24.4" stroke="#FFDE7A" stroke-width="2.2" stroke-linecap="round" fill="none" />
              </svg>
            </div>

            <!-- Kartu Jawaban Super Ramah Anak -->
            <div class="bg-white p-3.5 sm:p-5.5 rounded-3xl rounded-tl-xs border-2 border-[#8F8575]/20 shadow-sm text-[#2B3445] space-y-3 flex-1 min-w-0 overflow-hidden break-words">
              
              <!-- Badge Kategori Jawaban -->
              <div class="flex items-center justify-between gap-2 border-b border-[#8F8575]/15 pb-2.5">
                <span
                  class="inline-flex items-center gap-1.5 px-3 py-1 rounded-xl text-xs sm:text-sm font-bold border shadow-2xs"
                  :class="getSourceBadge(msg.sumber).color"
                >
                  <component :is="getSourceBadge(msg.sumber).icon" class="w-4 h-4" />
                  <span>{{ getSourceBadge(msg.sumber).label }}</span>
                </span>

                <!-- Tombol Dengarkan Jawaban -->
                <button
                  type="button"
                  @click="speakMessage(msg.id, msg.text)"
                  class="inline-flex items-center gap-1.5 text-xs sm:text-sm font-bold text-[#1E7A6F] hover:text-[#165B53] transition cursor-pointer px-3 py-1.5 rounded-xl hover:bg-[#7FD4C4]/15 active:scale-95"
                  :title="currentlySpeakingId === msg.id ? 'Hentikan suara' : 'Dengarkan suara Kak Defi'"
                >
                  <Volume2 class="w-4.5 h-4.5" :class="currentlySpeakingId === msg.id ? 'animate-pulse text-[#D97706]' : ''" />
                  <span>{{ currentlySpeakingId === msg.id ? 'Membaca...' : 'Dengarkan' }}</span>
                </button>
              </div>

              <!-- Teks Jawaban Ramah Anak (Besar, Jelas, & Menarik) -->
              <div
                class="text-base sm:text-lg leading-relaxed font-normal text-[#2B3445]"
                v-html="formatMarkdown(msg.text)"
              ></div>

              <!-- Tombol Petunjuk Bertahap (Scaffolding) -->
              <div
                v-if="msg.scaffolding?.jawaban_ditahan && (msg.originalQuestion || msg.photoFile)"
                class="pt-2 border-t border-[#8F8575]/15 flex flex-wrap items-center justify-between gap-2"
              >
                <span class="text-xs font-medium text-[#5B6474]">
                  Petunjuk {{ msg.scaffolding.tingkat }} dari 3
                </span>
                <button
                  type="button"
                  @click="requestNextHint(msg)"
                  :disabled="isLoading"
                  class="px-3.5 py-2 rounded-xl bg-[#FFDE7A] hover:bg-[#F5CE5E] text-[#2B3445] text-xs font-bold transition cursor-pointer disabled:opacity-50"
                >
                  {{ msg.scaffolding.tingkat_berikutnya === 3 ? 'Lihat Pembahasan Lengkap' : 'Lihat Pembahasan' }}
                </button>
              </div>

              <!-- Kotak Tips Cara Bertanya -->
              <div
                v-if="msg.panduanPrompt?.tips"
                class="p-3 rounded-2xl bg-[#FFF8F0] border border-[#8F8575]/25 space-y-1.5 text-xs text-[#2B3445]"
              >
                <p class="leading-relaxed text-[#5B6474]">{{ msg.panduanPrompt.tips }}</p>
                <button
                  v-if="msg.panduanPrompt.contoh_perbaikan"
                  type="button"
                  @click="applyPromptExample(msg.panduanPrompt.contoh_perbaikan)"
                  class="text-left font-semibold text-[#1E7A6F] hover:underline cursor-pointer"
                >
                  Coba contoh: "{{ msg.panduanPrompt.contoh_perbaikan }}"
                </button>
              </div>

              <!-- Tombol Saran Cepat Saat Pertanyaan Di Luar Topik -->
              <div
                v-if="msg.saranPertanyaan?.length"
                class="pt-1 flex flex-wrap gap-2"
              >
                <button
                  v-for="(saran, sIdx) in msg.saranPertanyaan"
                  :key="sIdx"
                  type="button"
                  @click="sendChip(saran)"
                  class="px-3 py-1.5 rounded-xl bg-[#FFF8F0] border border-[#1E7A6F]/30 hover:bg-[#7FD4C4]/20 text-[#1E7A6F] text-xs font-semibold transition cursor-pointer"
                >
                  {{ saran }}
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- QUICK CHIPS SUGGESTIONS (Hanya muncul jika baru mulai) -->
        <div v-if="messages.length <= 2" class="pt-2 space-y-2.5 pl-11 sm:pl-14">
          <p class="text-xs font-semibold text-[#5B6474]">
            Coba tanyakan contoh ini:
          </p>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="(chip, idx) in quickChips"
              :key="idx"
              type="button"
              @click="sendChip(chip.text)"
              class="px-3.5 py-2 rounded-2xl bg-white border border-[#8F8575]/25 hover:border-[#1E7A6F] hover:bg-[#FFF8F0] text-[#2B3445] text-xs sm:text-sm font-medium transition cursor-pointer text-left"
            >
              {{ chip.label }}
            </button>
          </div>
        </div>

        <!-- INDIKATOR DEFI SEDANG BERPIKIR (TYPING INDICATOR) -->
        <div v-if="isLoading" class="flex items-start gap-3">
          <div class="w-9 h-9 sm:w-10 sm:h-10 rounded-2xl bg-gradient-to-tr from-[#1E7A6F] to-[#7FD4C4] text-white flex items-center justify-center shrink-0 shadow-xs border border-white mt-1 animate-pulse">
            <Bot class="w-5 h-5" />
          </div>
          <div class="bg-white px-5 py-3.5 rounded-3xl rounded-tl-xs border-2 border-[#8F8575]/20 shadow-xs flex items-center gap-2.5">
            <span class="text-sm text-[#5B6474] font-medium">Kak Defi sedang berpikir</span>
            <div class="flex items-center gap-1.5">
              <span class="w-2 h-2 bg-[#1E7A6F] rounded-full animate-bounce [animation-delay:-0.3s]"></span>
              <span class="w-2 h-2 bg-[#1E7A6F] rounded-full animate-bounce [animation-delay:-0.15s]"></span>
              <span class="w-2 h-2 bg-[#1E7A6F] rounded-full animate-bounce"></span>
            </div>
          </div>
        </div>

      </div>

      <!-- PRATINJAU FOTO TERPILIH (JIKA ADA FOTO YANG AKAN DIUNGGAH) -->
      <div v-if="activeTab === 'chat' && photoPreviewUrl" class="px-4 py-3 bg-white border-t border-[#8F8575]/20 flex items-center justify-between gap-3 shrink-0">
        <div class="flex items-center gap-3 overflow-hidden">
          <img :src="photoPreviewUrl" alt="Thumbnail foto" class="w-12 h-12 object-cover rounded-xl border-2 border-[#1E7A6F]" />
          <div class="truncate text-xs sm:text-sm">
            <p class="font-bold text-[#2B3445] truncate">{{ selectedPhoto?.name }}</p>
            <p class="text-xs text-[#1E7A6F] font-semibold">Foto siap dikirim ke Kak Defi 📸</p>
          </div>
        </div>
        <button
          type="button"
          @click="removeSelectedPhoto"
          class="p-1.5 rounded-xl text-[#8F8575] hover:text-red-500 hover:bg-red-50 transition cursor-pointer"
          title="Batalkan foto"
        >
          <X class="w-4 h-4" />
        </button>
      </div>

      <!-- FOOTER FORM INPUT PESAN -->
      <footer v-if="activeTab === 'chat'" class="p-3.5 sm:p-4 bg-white border-t border-[#8F8575]/20 shrink-0">
        <form @submit.prevent="handleSend" class="flex items-center gap-2.5">
          
          <!-- Hidden Input Foto -->
          <input
            type="file"
            ref="fileInputRef"
            @change="onFileChange"
            accept="image/*"
            class="hidden"
          />

          <!-- Tombol Unggah Foto Soal -->
          <button
            type="button"
            @click="triggerFileInput"
            class="p-3 sm:p-3.5 rounded-2xl border-2 transition cursor-pointer shrink-0"
            :class="selectedPhoto ? 'bg-[#7FD4C4]/25 border-[#1E7A6F] text-[#1E7A6F]' : 'border-[#8F8575]/25 text-[#5B6474] hover:border-[#1E7A6F] hover:bg-[#FFF8F0]'"
            title="Kirim Foto Soal / Catatan"
          >
            <ImageIcon class="w-5 h-5 sm:w-6 sm:h-6" />
          </button>

          <!-- Input Teks -->
          <div class="relative flex-1">
            <input
              v-model="inputText"
              type="text"
              :placeholder="selectedPhoto ? 'Tuliskan pertanyaan foto ini...' : 'Tanya apa saja ke Kak Defi...'"
              class="w-full py-3 sm:py-3.5 pl-4 pr-3 rounded-2xl bg-[#FFF8F0]/70 border-2 border-[#8F8575]/25 focus:border-[#1E7A6F] focus:bg-white text-sm sm:text-base text-[#2B3445] placeholder-[#8F8575] focus:outline-none transition shadow-inner"
              :disabled="isLoading"
            />
          </div>

          <!-- Tombol Kirim -->
          <button
            type="submit"
            :disabled="(!inputText.trim() && !selectedPhoto) || isLoading"
            class="p-3 sm:p-3.5 rounded-2xl bg-[#1E7A6F] hover:bg-[#165B53] text-white shadow-xs transition cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed shrink-0 active:scale-95"
            title="Kirim Pesan"
          >
            <Send class="w-5 h-5 sm:w-6 sm:h-6" />
          </button>
        </form>

        <div class="mt-2 text-center text-xs text-[#8F8575]">
          PRISMA Defi AI • Pendamping Belajar Inklusif SD
        </div>
      </footer>

    </div>

  </div>
</template>

<style scoped>
/* Sembunyikan scrollbar horizontal untuk pill kelas */
.no-scrollbar::-webkit-scrollbar {
  display: none;
}
.no-scrollbar {
  -ms-overflow-style: none;
  scrollbar-width: none;
}
</style>
