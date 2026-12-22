export function useArea() {
  const hectares = ref(false)
  const unit = computed(() => hectares.value ? 'ha' : 'km²')
  const convert = (km2: number) => hectares.value ? km2 * 100 : km2
  const area = (km2: number) => convert(km2).toLocaleString('en', { maximumSignificantDigits: 5 }) + ' ' + unit.value
  return { hectares, unit, convert, area }
}
