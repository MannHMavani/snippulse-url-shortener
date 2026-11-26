import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const tablerSet = require('@iconify-json/tabler/icons.json')

const ROOT_DIR = path.resolve(import.meta.dirname, '..')
const SRC_DIR = path.join(ROOT_DIR, 'src')
const OUT_FILE = path.join(SRC_DIR, 'configs', 'bundledIcons.json')

function walkFiles(dir) {
  const results = []
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      results.push(...walkFiles(full))
    } else if (/\.(ts|tsx|js|jsx)$/.test(entry.name)) {
      results.push(full)
    }
  }
  return results
}

const iconNames = new Set()
const pattern = /tabler:([a-z0-9-]+)/g

for (const file of walkFiles(SRC_DIR)) {
  const content = fs.readFileSync(file, 'utf8')
  for (const match of content.matchAll(pattern)) {
    iconNames.add(match[1])
  }
}

const icons = {}
const aliases = {}
const missing = []

for (const name of [...iconNames].sort()) {
  if (tablerSet.icons?.[name]) {
    icons[name] = tablerSet.icons[name]
  } else if (tablerSet.aliases?.[name]) {
    const alias = tablerSet.aliases[name]
    aliases[name] = alias
    if (alias.parent && tablerSet.icons?.[alias.parent]) {
      icons[alias.parent] = tablerSet.icons[alias.parent]
    }
  } else {
    missing.push(name)
  }
}

if (missing.length > 0) {
  console.error('Unknown Tabler icon names:', missing.join(', '))
  process.exit(1)
}

const bundle = {
  prefix: 'tabler',
  width: tablerSet.width || 24,
  height: tablerSet.height || 24,
  icons,
  aliases
}

fs.writeFileSync(OUT_FILE, JSON.stringify(bundle, null, 2) + '\n', 'utf8')
console.log(`Bundled ${iconNames.size} Tabler icons into src/configs/bundledIcons.json`)
