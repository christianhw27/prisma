<script setup>
import { Search, X, RefreshCw } from '@lucide/vue'

defineProps({
  open: { type: Boolean, default: false },
  query: { type: String, default: '' },
  results: { type: Array, default: () => [] },
  isSearching: { type: Boolean, default: false }
})

const emit = defineEmits(['update:open', 'update:query', 'search', 'select'])
</script>

<template>
  <Teleport to="body">
    <Transition name="modal-fade">
      <div
        v-if="open"
        class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#2B3445]/60 backdrop-blur-xs font-['Lexend']"
        @click.self="emit('update:open', false)"
      >
        <div class="modal-panel bg-white rounded-3xl max-w-2xl w-full shadow-2xl border-2 border-[#8F8575]/30 overflow-hidden flex flex-col max-h-[85vh]">
        <div class="px-5 py-4 bg-[#FFF8F0] border-b-2 border-[#8F8575]/20 flex items-center justify-between gap-3">
          <div>
            <h3 class="font-bold font-['Baloo_2'] text-lg text-[#1E7A6F]">Cari Gambar Relevan</h3>
            <p class="text-xs text-[#5B6474]">Ketik kata kunci (misal: apel, jam, segitiga, buku, kucing)</p>
          </div>
          <button
            type="button"
            @click="emit('update:open', false)"
            class="p-2 rounded-xl hover:bg-black/5 text-[#5B6474] cursor-pointer"
          >
            <X class="w-5 h-5" />
          </button>
        </div>

        <form @submit.prevent="emit('search')" class="p-4 border-b border-[#8F8575]/15 flex items-center gap-2">
          <div class="relative flex-1">
            <Search class="w-4 h-4 text-[#8F8575] absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              :value="query"
              @input="emit('update:query', $event.target.value)"
              placeholder="Ketik kata kunci gambar..."
              class="w-full pl-10 pr-4 py-2.5 rounded-2xl border-2 border-[#8F8575]/30 bg-[#FFF8F0] focus:bg-white focus:border-[#1E7A6F] focus:outline-none text-sm text-[#2B3445]"
            />
          </div>
          <button
            type="submit"
            :disabled="isSearching"
            class="btn-prisma-mint px-5 py-2.5 rounded-2xl text-xs sm:text-sm font-bold text-[#FFF8F0] cursor-pointer shrink-0 disabled:opacity-60"
          >
            {{ isSearching ? 'Mencari...' : 'Cari' }}
          </button>
        </form>

        <div class="p-4 overflow-y-auto flex-1">
          <div v-if="isSearching" class="py-12 text-center space-y-2">
            <RefreshCw class="w-7 h-7 animate-spin text-[#1E7A6F] mx-auto" />
            <p class="text-xs font-semibold text-[#5B6474]">Mencari gambar relevan...</p>
          </div>

          <div v-else-if="results.length === 0" class="py-12 text-center text-sm text-[#5B6474]">
            Tidak ditemukan gambar untuk kata kunci tersebut. Coba kata lain ya!
          </div>

          <div v-else class="grid grid-cols-2 sm:grid-cols-3 gap-3">
            <button
              v-for="(img, idx) in results"
              :key="idx"
              type="button"
              @click="emit('select', img.url)"
              class="group rounded-2xl border-2 border-[#8F8575]/20 hover:border-[#1E7A6F] bg-[#FFF8F0]/50 overflow-hidden text-left transition cursor-pointer flex flex-col"
            >
              <div class="aspect-video w-full bg-white overflow-hidden">
                <img :src="img.url" :alt="img.title" class="w-full h-full object-contain group-hover:scale-105 transition-transform" />
              </div>
              <div class="p-2.5 flex items-center justify-between gap-1.5">
                <span class="text-[11px] font-bold text-[#2B3445] truncate">{{ img.title }}</span>
                <span class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-[#7FD4C4]/30 text-[#1E7A6F] shrink-0">{{ img.source }}</span>
              </div>
            </button>
          </div>
        </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
