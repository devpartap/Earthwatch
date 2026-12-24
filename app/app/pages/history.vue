<script setup lang="ts">
import { editEntry, listEntries, type Entry } from '../utils/library'
useSeoMeta({ title: 'History · EarthWatch', robots: 'noindex' })
const entries = ref<Entry[]>([])
const query = ref('')
const loading = ref(true)
const error = ref('')
const router = useRouter()
const groups = computed(() => {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const yesterday = new Date(today).setDate(today.getDate() - 1)
  const week = new Date(today).setDate(today.getDate() - 7)
  const groups: Record<string, Entry[]> = { Pinned: [], Today: [], Yesterday: [], 'Previous 7 days': [], Older: [] }
  for (const e of [...entries.value].sort((a, b) => b.updated - a.updated)) {
    if (![e.name, e.title, e.question, e.subtitle].join(' ').toLowerCase().includes(query.value.trim().toLowerCase())) continue
    const label = e.pinned ? 'Pinned' : e.updated >= +today ? 'Today' : e.updated >= yesterday ? 'Yesterday' : e.updated >= week ? 'Previous 7 days' : 'Older'
    groups[label]!.push(e)
  }
  return Object.entries(groups).filter(([, items]) => items.length)
})
async function refresh() {
  try { entries.value = await listEntries() }
  catch { error.value = 'Unable to read history. Check site storage permissions.' }
  finally { loading.value = false }
}
onMounted(refresh)
async function change(e: Entry, action: string) {
  let patch: Partial<Entry> | undefined
  if (action === 'rename') {
    const name = prompt('Investigation name', e.name || e.title)?.trim()
    if (!name) return
    patch = { name }
  } else if (action === 'pin') patch = { pinned: !e.pinned }
  else if (!confirm('Delete “' + (e.name || e.title) + '” and all its saved images from this browser?')) return
  try { await editEntry(e.id, patch); await refresh() }
  catch { error.value = 'Couldn’t update this investigation.' }
}
</script>

<template>
  <div class="library min-h-dvh px-[6vw] py-8">
    <nav class="flex items-center justify-between gap-2">
      <NuxtLink to="/" class="brand">EarthWatch</NuxtLink>
      <NuxtLink to="/" class="btn btn-primary rounded-full">＋ New<span class="hidden sm:inline"> investigation</span></NuxtLink>
    </nav>
    <div class="max-w-3xl mx-auto pt-16 pb-36">
      <h1 class="text-4xl font-medium tracking-tight">History</h1>
      <p class="text-neutral mt-3 text-sm">Saved only in this browser. Clearing site data removes your investigations.</p>
      <input v-if="entries.length" v-model="query" type="search" aria-label="Search history" placeholder="Search places and questions" class="w-full mt-7 px-5 py-3 rounded-full bg-white/5 border border-white/15 focus:outline-teal-200">
      <p v-if="error" role="alert" class="mt-8 text-amber-200">{{ error }}</p>
      <p v-else-if="loading" class="mt-8">Loading history…</p>
      <p v-else-if="!groups.length" class="mt-12 text-neutral">{{ query ? 'No matching investigations.' : 'Your investigations will appear here when you ask a question.' }}</p>
      <section v-for="[label, items] in groups" :key="label" class="mt-10">
        <h2 class="text-xs tracking-widest uppercase text-teal-200 mb-3">{{ label }}</h2>
        <article v-for="e in items" :key="e.id" class="relative flex items-center border-t border-white/10 hover:bg-white/5">
          <button class="flex gap-4 items-center flex-1 min-w-0 py-4 text-left cursor-pointer" @click="router.push({ path: '/', state: { investigation: e.id } })">
            <span class="size-16 shrink-0 rounded-2xl overflow-hidden grid place-items-center bg-gradient-to-br from-teal-800 to-slate-950">
              <img v-if="e.thumbnail" :src="e.thumbnail" alt="">
              <svg v-else width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="12" r="10"/><ellipse cx="12" cy="12" rx="5" ry="10"/><path d="M2 12h20"/></svg>
            </span>
            <span class="min-w-0 flex-1">
              <strong class="block truncate font-medium">{{ e.name || e.title }}</strong>
              <span class="block truncate text-sm text-neutral">{{ e.question }}</span>
              <span class="block truncate mt-1 text-xs text-sky-200">{{ e.subtitle }}</span>
            </span>
            <span class="hidden sm:block text-xs text-neutral">{{ new Date(e.updated).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) }}</span>
          </button>
          <div class="dropdown dropdown-end">
            <button class="btn btn-ghost rounded-full" tabindex="0" :aria-label="'Options for ' + (e.name || e.title)">•••</button>
            <div tabindex="-1" class="dropdown-content z-10 grid w-36 p-1 bg-zinc-900 border border-white/15 rounded-xl shadow-xl" @click="($event.target as HTMLElement).blur()">
              <button v-for="action in ['pin', 'rename', 'delete']" :key="action" class="btn btn-ghost justify-start capitalize" :class="{ 'text-rose-300': action === 'delete' }" @click="change(e, action)">{{ action === 'pin' && e.pinned ? 'Unpin' : action }}</button>
            </div>
          </div>
        </article>
      </section>
    </div>
  </div>
</template>

<style scoped>
.library { background: radial-gradient(ellipse at top right, #102327, transparent 55%), #060709; }
</style>
