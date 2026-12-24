export interface Entry {
  id: string
  title: string
  question: string
  updated: number
  subtitle: string
  thumbnail?: string
  pinned?: boolean
  name?: string
}

let connection: Promise<IDBDatabase> | undefined
function open() {
  return connection ??= new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open('earthwatch', 1)
    request.onupgradeneeded = () => {
      request.result.createObjectStore('entries', { keyPath: 'id' })
      request.result.createObjectStore('fields')
    }
    request.onerror = () => reject(request.error)
    request.onsuccess = () => resolve(request.result)
  })
}

function finished(tx: IDBTransaction) {
  return new Promise<void>((resolve, reject) => {
    tx.oncomplete = () => resolve()
    tx.onabort = () => reject(tx.error)
  })
}

const range = (id: string) => IDBKeyRange.bound([id], [id, []])

export async function hasEntries() {
  const tx = (await open()).transaction('entries')
  const request = tx.objectStore('entries').count()
  await finished(tx)
  return request.result > 0
}

export async function listEntries(): Promise<Entry[]> {
  const tx = (await open()).transaction('entries')
  const request = tx.objectStore('entries').getAll()
  await finished(tx)
  return request.result
}

export async function editEntry(id: string, changes?: Partial<Entry>) {
  const tx = (await open()).transaction(['entries', 'fields'], 'readwrite')
  const entries = tx.objectStore('entries')
  if (changes) {
    const request = entries.get(id)
    request.onsuccess = () => {
      if (request.result) entries.put({ ...request.result, ...changes })
    }
  } else {
    entries.delete(id)
    tx.objectStore('fields').delete(range(id))
  }
  await finished(tx)
}

// Keep the API's JPEG bytes intact, including masks and nested comparison layers.
function pack(value: unknown): unknown {
  if (typeof value === 'string' && value.startsWith('data:image/jpeg;base64,')) {
    const bytes = Uint8Array.from(atob(value.slice(23)), c => c.charCodeAt(0))
    return new Blob([bytes], { type: 'image/jpeg' })
  }
  if (Array.isArray(value)) return value.map(pack)
  if (value && typeof value === 'object')
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, pack(item)]))
  return value
}

async function unpack(value: unknown): Promise<unknown> {
  if (value instanceof Blob) return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(value)
  })
  if (Array.isArray(value)) return Promise.all(value.map(unpack))
  if (value && typeof value === 'object')
    return Object.fromEntries(await Promise.all(Object.entries(value).map(async ([key, item]) => [key, await unpack(item)])))
  return value
}

// Store fields separately so moving the map never rewrites the imagery.
export async function writeFields(entry: Entry, changes: Record<string, unknown>, create: boolean) {
  const data = Object.entries(changes).map(([key, value]) => ({ key, value: pack(value) }))
  const tx = (await open()).transaction(['entries', 'fields'], 'readwrite')
  const entries = tx.objectStore('entries')
  const request = entries.get(entry.id)
  request.onsuccess = () => {
    if (!create && !request.result) return tx.abort()
    entries.put({ ...request.result, ...entry })
    const fields = tx.objectStore('fields')
    for (const { key, value } of data) {
      if (value === undefined) fields.delete([entry.id, key])
      else fields.put({ key, value }, [entry.id, key])
    }
  }
  await finished(tx)
}

export async function readFields(id: string) {
  const tx = (await open()).transaction('fields')
  const request = tx.objectStore('fields').getAll(range(id))
  await finished(tx)
  if (!request.result.length) throw Error('Missing investigation')
  return Object.fromEntries(await Promise.all(request.result.map(async ({ key, value }) => [key, await unpack(value)])))
}
