// Garde-fou du build (DEC-042) : une URL listée deux fois dans le précache fait échouer
// l'installation du service worker (Workbox « add-to-cache-list-conflicting-entries ») ;
// il s'active alors sans rien mettre en cache, et l'application ne s'ouvre plus hors ligne.
import { readFileSync } from 'node:fs'

const sw = readFileSync(new URL('../dist/sw.js', import.meta.url), 'utf8')
const urls = [...sw.matchAll(/\{url:"([^"]+)"/g)].map((m) => m[1])
const doublons = [...new Set(urls.filter((u, i) => urls.indexOf(u) !== i))]
if (urls.length === 0) {
  console.error('verifier-precache : aucune entrée de précache trouvée dans dist/sw.js')
  process.exit(1)
}
if (doublons.length > 0) {
  console.error(`verifier-precache : entrées en double dans le précache : ${doublons.join(', ')}`)
  process.exit(1)
}
for (const requise of ['index.html']) {
  if (!urls.includes(requise)) {
    console.error(`verifier-precache : ${requise} absent du précache (ouverture hors ligne impossible)`)
    process.exit(1)
  }
}
console.log(`verifier-precache : ${urls.length} entrées, aucune en double`)
