// RETOUCHES-1129 (O1) — extrait du front tout le TEXTE qui peut s'afficher : texte JSX et chaînes
// littérales (y compris gabarits `…`), SANS les commentaires (le compilateur TypeScript les ignore).
// Sortie JSON : [{ f, l, t }] (fichier relatif à frontend/, ligne, texte). Lu par
// scripts/retouches_1129_noms_internes.py.
import ts from 'typescript'
import fs from 'node:fs'
import path from 'node:path'

const RACINE = new URL('../../', import.meta.url).pathname
const out = []
function parcourir(dir) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name)
    if (e.isDirectory()) { if (e.name !== '__fixtures__' && e.name !== '__tests__') parcourir(p); continue }
    if (!/\.(tsx?|)$/.test(e.name) || !/\.tsx?$/.test(e.name) || /\.test\./.test(e.name) || /harness/.test(e.name)) continue
    const src = fs.readFileSync(p, 'utf-8')
    const sf = ts.createSourceFile(p, src, ts.ScriptTarget.Latest, true, p.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS)
    const visite = (n) => {
      let t = null
      if (ts.isJsxText(n)) t = n.text
      else if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n)) {
        // les chemins d'import ne s'affichent pas
        if (!(n.parent && (ts.isImportDeclaration(n.parent) || ts.isExportDeclaration(n.parent)))) t = n.text
      } else if (ts.isTemplateHead(n) || ts.isTemplateMiddle(n) || ts.isTemplateTail(n)) t = n.text
      if (t && t.trim()) out.push({ f: path.relative(RACINE, p), l: sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1, t })
      ts.forEachChild(n, visite)
    }
    visite(sf)
  }
}
parcourir(path.join(RACINE, 'src'))
process.stdout.write(JSON.stringify(out))
