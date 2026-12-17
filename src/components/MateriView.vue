<script setup>
import { ref, computed } from 'vue'
import {
  materiList,
  getKelasFromLevel,
  KELAS_SD_OPTIONS
} from '../lib/materiService'
import {
  ArrowRight,
  Film,
  RotateCcw,
  Sparkles,
  Clock,
  Video,
  BookOpen,
  Search,
  X,
  LayoutGrid,
  List
} from '@lucide/vue'
import DoodleOrnament from './DoodleOrnament.vue'
import { playButtonPop } from '../lib/soundEffects'

const props = defineProps({
  searchQuery: { type: String, default: '' }
})

const emit = defineEmits(['openDetail'])

const handleOpenItem = (item) => {
  playButtonPop()
  emit('openDetail', item)
}

// Filter States (Khusus Jenjang SD: Kelas 1 sampai 6)
const selectedKelas = ref('Semua')
const localSearch = ref('')
const viewLayout = ref('table') // 'table' (default horizontal) | 'card' (grid 3 kolom)

// Gabungkan pencarian lokal di Katalog Materi dengan searchQuery dari props (jika ada)
const effectiveSearch = computed(() => (localSearch.value || props.searchQuery || '').trim())

// Filter Options
const kelasOptions = ['Semua', ...KELAS_SD_OPTIONS]

// Detection for Category in Development (Empty category in database vs search mismatch)
const isCategoryInDevelopment = computed(() => {
  if (filteredMateri.value.length > 0) return false
  if (effectiveSearch.value !== '') return false

  const categoryTotal = materiList.value.filter((item) => {
    if (selectedKelas.value !== 'Semua') {
      const k = getKelasFromLevel(item.level)
      if (k !== selectedKelas.value) return false
    }
    return true
  }).length

  return categoryTotal === 0
})

const developmentCategoryLabel = computed(() => {
  return selectedKelas.value !== 'Semua' ? selectedKelas.value : 'Kategori Ini'
})

const hasActiveFilter = computed(() =>
  selectedKelas.value !== 'Semua' ||
  effectiveSearch.value !== ''
)

const filteredMateri = computed(() => {
  return materiList.value.filter((item) => {
    if (selectedKelas.value !== 'Semua') {
      const k = getKelasFromLevel(item.level)
      if (k !== selectedKelas.value) return false
    }
    if (effectiveSearch.value) {
      const q = effectiveSearch.value.toLowerCase()
      if (
        !item.title?.toLowerCase().includes(q) &&
        !item.description?.toLowerCase().includes(q) &&
        !item.mataPelajaran?.toLowerCase().includes(q) &&
        !item.level?.toLowerCase().includes(q)
      ) return false
    }
    return true
  })
})

const resetFilters = () => {
  playButtonPop()
  selectedKelas.value = 'Semua'
  localSearch.value = ''
}
</script>

<template>
  <div
    class="w-full flex flex-col flex-1 pt-24 sm:pt-28 pb-12 px-4 sm:px-6 lg:px-10 space-y-4 sm:space-y-5 bg-[#FFF8F0] relative overflow-hidden"
  >
    <div class="w-full max-w-[1440px] mx-auto space-y-4 sm:space-y-5 relative z-10 animate-soft-pop">

      <!-- ==================== 1. AREA HEADER HALAMAN ==================== -->
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-center px-1 py-1 relative">
        <!-- Text Left -->
        <div class="lg:col-span-8 space-y-1.5 text-left">
          <h1 class="font-['Baloo_2'] text-3xl sm:text-5xl font-bold text-[#2B3445] tracking-tight leading-tight">
            Jelajahi Materi Pembelajaran
          </h1>
          
          <p class="text-sm sm:text-base text-[#5B6474] font-normal leading-relaxed max-w-xl">
            Temukan media pembelajaran yang ramah dan adaptif untuk setiap anak.
          </p>
        </div>

        <!-- Banner Artwork Right -->
        <div class="lg:col-span-4 flex justify-center lg:justify-end pointer-events-none relative select-none">
          <img
            src="/Banner_Materi.jpg"
            alt="Artwork Notebook Prisma"
            class="w-full max-w-[170px] sm:max-w-[190px] lg:max-w-[210px] h-auto object-contain drop-shadow-sm hover:scale-105 transition-transform duration-500 rounded-2xl"
          />
        </div>
      </div>

      <!-- ==================== 2. KONTAINER LUAR UTAMA ==================== -->
      <div class="card-prisma p-5 sm:p-7 lg:p-8 space-y-6 sm:space-y-8 relative z-10">
        
        <!-- ==================== 3A. BAGIAN FILTER ==================== -->
        <div class="space-y-4">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2">
              <span class="text-xs font-semibold text-[#2B3445] uppercase tracking-wider">Kategori Filter</span>
              <span v-if="hasActiveFilter" class="w-2 h-2 rounded-full bg-[#1E7A6F]"></span>
            </div>

            <button
              v-if="hasActiveFilter"
              @click="resetFilters"
              class="btn-prisma-white inline-flex items-center gap-1.5 px-3 py-1 text-xs font-semibold cursor-pointer"
            >
              <RotateCcw class="w-3.5 h-3.5 text-[#1E7A6F]" />
              <span>Reset Filter</span>
            </button>
          </div>

          <!-- Filter Area -->
          <div class="space-y-4 bg-[#FFF8F0] p-4 sm:p-5 rounded-2xl border border-[#8F8575]/20">
            <!-- Cari Materi -->
            <div class="space-y-1.5 text-left">
              <label class="text-xs font-semibold text-[#2B3445] block">
                Cari Materi
              </label>
              <div class="relative">
                <Search class="w-4 h-4 text-[#5B6474] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  v-model="localSearch"
                  type="text"
                  placeholder="Ketik judul materi, topik, atau mata pelajaran (misal: Pecahan, Panjang, Tomat)..."
                  class="w-full pl-10 pr-10 py-2.5 sm:py-3 rounded-2xl border-2 border-[#8F8575]/25 bg-white text-xs sm:text-sm text-[#2B3445] font-medium focus:border-[#1E7A6F] focus:outline-none transition"
                />
                <button
                  v-if="localSearch"
                  type="button"
                  @click="localSearch = ''"
                  class="absolute right-3 top-1/2 -translate-y-1/2 p-1 rounded-full hover:bg-black/5 text-[#5B6474] cursor-pointer"
                  title="Hapus pencarian"
                >
                  <X class="w-4 h-4" />
                </button>
              </div>
            </div>

            <!-- Filter: Tingkat Kelas -->
            <div class="space-y-2 text-left">
              <label class="text-xs font-semibold text-[#2B3445] block">
                Tingkat Kelas
              </label>
              <div class="flex flex-wrap gap-2">
                <button
                  v-for="(opt, idx) in kelasOptions"
                  :key="opt"
                  @click="selectedKelas = opt; playButtonPop()"
                  :class="[
                    'px-4 py-1.5 rounded-full text-xs font-semibold transition cursor-pointer border',
                    selectedKelas === opt
                      ? [
                          'bg-[#1E7A6F] text-white border-[#1E7A6F]',
                          'bg-[#EF4444] text-white border-[#EF4444]',
                          'bg-[#F97316] text-white border-[#F97316]',
                          'bg-[#16A34A] text-white border-[#16A34A]',
                          'bg-[#2563EB] text-white border-[#2563EB]',
                          'bg-[#7C3AED] text-white border-[#7C3AED]',
                          'bg-[#1E7A6F] text-white border-[#1E7A6F]'
                        ][idx % 7]
                      : 'bg-white text-[#2B3445] border-[#8F8575]/30 hover:border-[#2563EB]'
                  ]"
                >
                  {{ opt }}
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- ==================== 3B. ITEM MATERI ==================== -->
        <div class="space-y-6 pt-2">
          <!-- Count info & Layout Switcher -->
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="text-xs text-[#5B6474] font-normal text-left">
              Menampilkan <strong class="text-[#2B3445] font-semibold text-sm">{{ filteredMateri.length }}</strong> materi pembelajaran
            </div>

            <!-- Switch Layout: Tabel (Default) <-> 3 Kartu -->
            <div
              class="inline-flex items-center p-1 rounded-xl bg-[#FFF8F0] border border-[#8F8575]/30 shadow-xs"
              role="group"
              aria-label="Pilih tampilan daftar materi"
            >
              <button
                type="button"
                @click="viewLayout = 'table'; playButtonPop()"
                :class="[
                  'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer',
                  viewLayout === 'table'
                    ? 'bg-[#1E7A6F] text-white shadow-xs'
                    : 'text-[#5B6474] hover:text-[#2B3445]'
                ]"
                title="Tampilan Tabel / Daftar"
              >
                <List class="w-3.5 h-3.5" />
                <span>Tabel</span>
              </button>
              <button
                type="button"
                @click="viewLayout = 'card'; playButtonPop()"
                :class="[
                  'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer',
                  viewLayout === 'card'
                    ? 'bg-[#1E7A6F] text-white shadow-xs'
                    : 'text-[#5B6474] hover:text-[#2B3445]'
                ]"
                title="Tampilan 3 Kartu"
              >
                <LayoutGrid class="w-3.5 h-3.5" />
                <span>Kartu</span>
              </button>
            </div>
          </div>

          <!-- Empty State Case 1: Category in Development -->
          <div
            v-if="filteredMateri.length === 0 && isCategoryInDevelopment"
            class="bg-[#FFF8F0] rounded-2xl p-8 sm:p-12 border border-dashed border-[#8F8575]/40 text-center space-y-4 shadow-sm relative overflow-hidden animate-soft-pop"
          >
            <div class="w-16 h-16 rounded-2xl bg-[#FFDE7A] text-[#2B3445] flex items-center justify-center mx-auto border border-[#8F8575]/25">
              <Sparkles class="w-8 h-8 text-[#1E7A6F]" />
            </div>

            <div class="space-y-1.5 max-w-md mx-auto">
              <span class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-white text-[#1E7A6F] border border-[#8F8575]/30">
                Tahap Penyusunan Modul
              </span>
              <h3 class="font-['Baloo_2'] text-lg sm:text-xl font-bold text-[#2B3445] pt-1">
                Modul {{ developmentCategoryLabel }} Segera Hadir
              </h3>
              <p class="text-xs sm:text-sm text-[#5B6474] font-normal leading-relaxed">
                Tim kurikulum Prisma sedang aktif menyusun media pembelajaran adaptif untuk jenjang SD. Silakan jelajahi modul lain yang sudah tersedia.
              </p>
            </div>

            <div class="flex flex-col sm:flex-row items-center justify-center gap-3 pt-2">
              <button
                @click="resetFilters"
                class="btn-prisma-mint px-5 py-2.5 text-xs font-semibold transition cursor-pointer flex items-center justify-center gap-2"
              >
                <BookOpen class="w-4 h-4 text-[#1E7A6F]" />
                <span>Lihat Semua Modul SD</span>
              </button>
            </div>
          </div>

          <!-- Empty State Case 2: Filter / Search Query No Match -->
          <div
            v-else-if="filteredMateri.length === 0"
            class="bg-[#FFF8F0] rounded-2xl p-8 sm:p-10 border border-[#8F8575]/30 text-center space-y-4"
          >
            <div class="w-16 h-16 rounded-2xl bg-white border border-[#8F8575]/25 flex items-center justify-center mx-auto shadow-xs">
              <Film class="w-7 h-7 text-[#5B6474]" />
            </div>
            <div class="space-y-1">
              <h3 class="font-['Baloo_2'] text-base font-bold text-[#2B3445]">Tidak Ada Materi yang Cocok</h3>
              <p class="text-xs sm:text-sm text-[#5B6474] max-w-sm mx-auto font-normal">
                Kombinasi filter atau kata kunci pencarian tersebut tidak menemukan hasil. Coba ubah atau reset filter.
              </p>
            </div>
            <button
              @click="resetFilters"
              class="btn-prisma-white px-5 py-2.5 text-xs font-semibold cursor-pointer"
            >
              Reset Filter
            </button>
          </div>

          <!-- MATERI LAYOUT 1: TABEL / LIST HORIZONTAL (DEFAULT) -->
          <template v-if="viewLayout === 'table'">
            <div
              v-for="item in filteredMateri"
              :key="item.id"
              class="bg-white rounded-2xl border border-[#8F8575]/25 overflow-hidden p-5 sm:p-6 shadow-sm hover:border-[#1E7A6F] transition-all duration-200 flex flex-col md:flex-row items-stretch gap-6 group"
            >
            <!-- Left Thumbnail Image -->
            <div class="w-full md:w-64 lg:w-72 h-48 md:h-auto min-h-[200px] rounded-2xl overflow-hidden shrink-0 bg-[#FFF8F0] relative border-2 border-[#8F8575]/20">
              <img
                :src="item.image || '/es_batu_card.jpg'"
                :alt="item.title"
                loading="lazy"
                class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
              />
              <!-- Badge Jenjang & Mapel -->
              <span
                class="absolute top-3 left-3 px-3 py-1 rounded-full text-xs font-semibold text-[#1E7A6F] bg-white border border-[#8F8575]/30 shadow-xs"
              >
                {{ getKelasFromLevel(item.level) }} • {{ item.mataPelajaran || 'IPAS' }}
              </span>
            </div>

            <!-- Right Details & Content -->
            <div class="flex-1 flex flex-col justify-between space-y-4 text-left">
              <div class="space-y-2">
                <h2 class="font-['Baloo_2'] text-xl sm:text-2xl font-bold text-[#2B3445] group-hover:text-[#1E7A6F] transition-colors leading-tight">
                  {{ item.title }}
                </h2>
                <p class="text-xs font-semibold text-[#5B6474]">
                  {{ item.level }}
                </p>
                <p class="text-xs sm:text-sm text-[#2B3445] font-normal leading-relaxed max-w-2xl">
                  {{ item.description }}
                </p>
              </div>

              <!-- Apa yang akan kamu pelajari? (Learning Points) -->
              <div class="space-y-2 pt-1">
                <h3 class="font-['Baloo_2'] text-sm sm:text-base font-bold text-[#2B3445]">
                  Apa yang akan kamu pelajari?
                </h3>
                <div class="flex items-center gap-2 flex-wrap">
                  <div
                    v-for="(lp, idx) in (item.learningPoints || [{ title: 'Mencair' }, { title: 'Menguap' }, { title: 'Mengembun' }])"
                    :key="lp.id || idx"
                    class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#FFF8F0] border border-[#8F8575]/25 text-xs font-semibold text-[#2B3445]"
                  >
                    <Sparkles class="w-3.5 h-3.5 text-[#1E7A6F]" />
                    <span>{{ typeof lp === 'string' ? lp : lp.title }}</span>
                  </div>
                </div>
              </div>

              <!-- Meta Info Row (Durasi, Aktivitas, Pilihan Belajar) -->
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-3 border-t border-[#8F8575]/20 text-xs text-[#5B6474] font-normal">
                <div class="flex items-center gap-2 text-[#2B3445]">
                  <Clock class="w-4 h-4 text-[#1E7A6F] shrink-0" />
                  <div>
                    <span class="block text-xs text-[#5B6474]">Durasi</span>
                    <span class="font-semibold text-[#2B3445]">{{ item.duration || '± 4 menit' }}</span>
                  </div>
                </div>
                <div class="flex items-center gap-2 text-[#2B3445]">
                  <Video class="w-4 h-4 text-[#1E7A6F] shrink-0" />
                  <div>
                    <span class="block text-xs text-[#5B6474]">Aktivitas</span>
                    <span class="font-semibold text-[#2B3445]">{{ item.activityType || 'Video + Aktivitas' }}</span>
                  </div>
                </div>
                <div class="flex items-center gap-2 text-[#2B3445]">
                  <Sparkles class="w-4 h-4 text-[#1E7A6F] shrink-0" />
                  <div>
                    <span class="block text-xs text-[#5B6474]">Format Belajar</span>
                    <span class="font-semibold text-[#2B3445]">{{ item.activityType || 'Video + Aktivitas' }}</span>
                  </div>
                </div>
              </div>

              <!-- Bottom Row: CTA Button -->
              <div class="flex justify-end pt-3 border-t border-[#8F8575]/20">
                <button
                  @click="handleOpenItem(item)"
                  class="btn-prisma-mint px-6 py-3 text-xs font-semibold flex items-center gap-2 cursor-pointer shrink-0 shadow-sm transition active:scale-95 rounded-2xl"
                >
                  <span>Mulai Petualangan</span>
                  <ArrowRight class="w-4 h-4 text-[#1E7A6F]" />
                </button>
              </div>
            </div>
          </div>
          </template>

          <!-- MATERI LAYOUT 2: GRID 3 KARTU KEBAWAH -->
          <div
            v-else
            class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6"
          >
            <div
              v-for="item in filteredMateri"
              :key="item.id"
              class="bg-white rounded-2xl border border-[#8F8575]/25 overflow-hidden shadow-sm hover:border-[#1E7A6F] hover:-translate-y-0.5 transition-all duration-200 flex flex-col group"
            >
              <!-- Top Thumbnail -->
              <div class="w-full h-48 bg-[#FFF8F0] relative overflow-hidden border-b border-[#8F8575]/20">
                <img
                  :src="item.image || '/es_batu_card.jpg'"
                  :alt="item.title"
                  loading="lazy"
                  class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
                />
                <span class="absolute top-3 left-3 px-3 py-1 rounded-full text-xs font-semibold text-[#1E7A6F] bg-white border border-[#8F8575]/30 shadow-xs">
                  {{ getKelasFromLevel(item.level) }} • {{ item.mataPelajaran || 'IPAS' }}
                </span>
              </div>

              <!-- Card Body -->
              <div class="p-5 flex-1 flex flex-col justify-between space-y-4 text-left">
                <div class="space-y-2">
                  <p class="text-[11px] font-semibold text-[#5B6474]">
                    {{ item.level }}
                  </p>
                  <h2 class="font-['Baloo_2'] text-lg font-bold text-[#2B3445] group-hover:text-[#1E7A6F] transition-colors leading-snug line-clamp-2">
                    {{ item.title }}
                  </h2>
                  <p class="text-xs text-[#5B6474] font-normal leading-relaxed line-clamp-3">
                    {{ item.description }}
                  </p>

                  <!-- Compact Learning Points -->
                  <div class="flex items-center gap-1.5 flex-wrap pt-1">
                    <div
                      v-for="(lp, idx) in (item.learningPoints || [{ title: 'Mencair' }, { title: 'Menguap' }, { title: 'Mengembun' }]).slice(0, 3)"
                      :key="lp.id || idx"
                      class="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#FFF8F0] border border-[#8F8575]/25 text-[11px] font-semibold text-[#2B3445]"
                    >
                      <Sparkles class="w-3 h-3 text-[#1E7A6F] shrink-0" />
                      <span class="truncate max-w-[130px]">{{ typeof lp === 'string' ? lp : lp.title }}</span>
                    </div>
                  </div>
                </div>

                <!-- Meta + CTA -->
                <div class="space-y-3 pt-3 border-t border-[#8F8575]/20">
                  <div class="flex items-center justify-between gap-2 text-[11px] text-[#5B6474]">
                    <span class="inline-flex items-center gap-1.5 text-[#2B3445] font-medium">
                      <Clock class="w-3.5 h-3.5 text-[#1E7A6F]" />
                      {{ item.duration || '± 4 menit' }}
                    </span>
                    <span class="inline-flex items-center gap-1.5 text-[#2B3445] font-medium">
                      <Video class="w-3.5 h-3.5 text-[#1E7A6F]" />
                      {{ item.activityType || 'Video + Aktivitas' }}
                    </span>
                  </div>

                  <button
                    @click="handleOpenItem(item)"
                    class="btn-prisma-mint w-full py-2.5 px-4 text-xs font-semibold flex items-center justify-center gap-2 cursor-pointer shadow-sm transition active:scale-95 rounded-xl"
                  >
                    <span>Mulai Petualangan</span>
                    <ArrowRight class="w-4 h-4 text-[#1E7A6F]" />
                  </button>
                </div>
              </div>
            </div>
          </div>

        </div>

      </div>

    </div>
  </div>
</template>
