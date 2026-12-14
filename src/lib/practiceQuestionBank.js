/**
 * Lazy-loader Bank Soal Latihan PRISMA (1.440 soal unik di public/practice-bank/*.json)
 * 8 materi × 6 kelas (1–6) × 3 tingkat (mudah/sedang/sulit) × 10 soal = 180 soal/materi.
 * Hanya mengunduh JSON topik yang dipilih siswa agar bundle utama tetap ringan.
 */

const SLUG_MAP = {
  pancasila: 'pancasila',
  ppkn: 'pancasila',
  pkn: 'pancasila',
  pjok: 'pjok',
  'seni budaya': 'seni-budaya',
  seni: 'seni-budaya',
  sbdp: 'seni-budaya',
  ipa: 'ipa',
  'ilmu pengetahuan alam': 'ipa',
  'pengetahuan alam': 'ipa',
  ips: 'ips',
  'ilmu pengetahuan sosial': 'ips',
  'pengetahuan sosial': 'ips',
  ipas: 'ipas',
  'bahasa inggris': 'bahasa-inggris',
  'bahasa indonesia': 'bahasa-indonesia',
  'b. indonesia': 'bahasa-indonesia',
  'b indonesia': 'bahasa-indonesia'
}

const topicCache = new Map()

export function getTopicBankSlug(topik) {
  const lower = String(topik || '').toLowerCase().trim()
  return SLUG_MAP[lower] || null
}

export async function loadPracticeTopicBank(topik) {
  const slug = getTopicBankSlug(topik)
  if (!slug) return null
  if (topicCache.has(slug)) return topicCache.get(slug)

  try {
    const res = await fetch(`/practice-bank/${slug}.json`)
    if (!res.ok) return null
    const data = await res.json()
    topicCache.set(slug, data)
    return data
  } catch (err) {
    console.warn(`[Practice Bank] Gagal memuat /practice-bank/${slug}.json:`, err)
    return null
  }
}

export function extractGradeBankQuestions(topicMap, kelas = 3, tingkat = 'sedang') {
  if (!topicMap || typeof topicMap !== 'object') return []

  const k = String(Math.max(1, Math.min(6, Number(kelas) || 3)))
  const gradeBucket = topicMap[k]
  if (!gradeBucket || typeof gradeBucket !== 'object') return []

  const diff = String(tingkat || 'sedang').toLowerCase()
  const order = diff === 'mudah'
    ? ['mudah', 'sedang', 'sulit']
    : diff === 'sulit'
      ? ['sulit', 'sedang', 'mudah']
      : ['sedang', 'mudah', 'sulit']

  const ordered = []
  for (const level of order) {
    const items = Array.isArray(gradeBucket[level]) ? gradeBucket[level] : []
    for (const row of items) {
      if (!Array.isArray(row) || row.length < 2) continue
      const [pertanyaan, kunci, kataKunci = '', hint1 = '', hint2 = ''] = row
      ordered.push({
        pertanyaan,
        kunci,
        kata_kunci: kataKunci,
        tingkat: level,
        petunjuk: [hint1, hint2].filter(Boolean)
      })
    }
  }
  return ordered
}
