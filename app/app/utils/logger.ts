import { createConsola, LogLevels } from 'consola'

export const logger = createConsola({
  level: import.meta.dev ? LogLevels.info : LogLevels.warn,
}).withTag('EarthWatch')
