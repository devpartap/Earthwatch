<script setup lang="ts">
const content = ref<HTMLElement>()
const feedback = ref('')
let reset: ReturnType<typeof setTimeout>

async function copyInfo() {
  if (!content.value) return
  // Include collapsed quarters and their rejected scenes without changing the view.
  const copy = content.value.cloneNode(true) as HTMLElement
  for (const link of copy.querySelectorAll('a')) link.replaceWith(`${link.textContent} ${link.href}\n`)
  for (const element of copy.querySelectorAll('p, strong, summary, br')) element.after('\n')
  try {
    await navigator.clipboard.writeText(copy.textContent!.trim())
    feedback.value = 'Copied'
  } catch {
    feedback.value = 'Couldn’t copy. Check clipboard permissions.'
  }
  clearTimeout(reset)
  reset = setTimeout(() => { feedback.value = '' }, 3000)
}

onBeforeUnmount(() => clearTimeout(reset))
</script>

<template>
  <details class="report-info">
    <summary class="report-toggle">Info</summary>
    <div class="flex items-center gap-2 mb-2">
      <button type="button" class="action" @click="copyInfo">Copy info</button>
      <span role="status" class="text-xs">{{ feedback }}</span>
    </div>
    <div ref="content" class="[&>p]:mb-2"><slot /></div>
  </details>
</template>
