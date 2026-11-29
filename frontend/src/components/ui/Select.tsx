// RETOUCHES-1129 (chantier listes) — liste déroulante PARTAGÉE de l'app, au style LABUSE.
// Avant : un <select> natif dont la LISTE ouverte était dessinée par le système (grise, hors charte).
// Maintenant : déclencheur stylé par l'appelant (`className`, comme avant) + volet `.floating` rendu
// par l'app (option courante en vert cochée, option survolée teintée), même grammaire que « Déplacer ».
//
// L'API ne change pas : les appelants écrivent toujours `<Select value onChange={(e) => e.target.value}>`
// avec des `<option>` / `<optgroup>` enfants. Un <select> natif CACHÉ reste dans le DOM : il porte la
// valeur, les attributs `data-*` et la `ref` (tests et scripts de capture continuent de le trouver).
//
// Accessibilité (motif WAI-ARIA « combobox sans saisie ») : le déclencheur est un bouton
// role="combobox" (aria-expanded, aria-controls, aria-activedescendant) ; le volet est un
// role="listbox" d'options role="option" aria-selected. Clavier : ↑/↓ (ouvre et déplace),
// Début/Fin, Page↑/Page↓, Entrée/Espace (choisit), Échap (ferme), Tab (choisit et sort),
// frappe de lettres (va à la première option qui commence par ces lettres). Le focus reste sur le
// déclencheur ; un <label> qui l'entoure lui donne son nom (le bouton est son premier contrôle).
import {
  Children, Fragment, forwardRef, isValidElement, useCallback, useEffect, useId, useLayoutEffect, useMemo,
  useRef, useState,
  type ChangeEvent, type FocusEventHandler, type KeyboardEvent, type ReactNode, type SelectHTMLAttributes,
} from 'react'
import { createPortal } from 'react-dom'

type Opt = { value: string; label: string; disabled: boolean; group: string | null }

// Texte brut d'un nœud React (les libellés d'option sont souvent composés : `Surface : {o.label}`).
function texte(n: ReactNode): string {
  if (n == null || typeof n === 'boolean') return ''
  if (typeof n === 'string' || typeof n === 'number') return String(n)
  if (Array.isArray(n)) return n.map(texte).join('')
  if (isValidElement(n)) return texte((n.props as { children?: ReactNode }).children)
  return ''
}

// Aplatit les enfants (tableaux, fragments, conditions) en options ; `<optgroup>` donne un groupe.
function lireOptions(children: ReactNode, group: string | null = null, out: Opt[] = []): Opt[] {
  Children.forEach(children, (c) => {
    if (!isValidElement(c)) return
    const p = c.props as { value?: unknown; children?: ReactNode; disabled?: boolean; label?: string }
    if (c.type === Fragment) lireOptions(p.children, group, out)
    else if (c.type === 'optgroup') lireOptions(p.children, p.label ?? null, out)
    else if (c.type === 'option') {
      const label = texte(p.children)
      out.push({ value: p.value === undefined ? label : String(p.value), label, disabled: !!p.disabled, group })
    }
  })
  return out
}

type Props = SelectHTMLAttributes<HTMLSelectElement> & { wrapClassName?: string }

export const Select = forwardRef<HTMLSelectElement, Props>(function Select(
  { className = '', wrapClassName = '', children, value, defaultValue, onChange, disabled, id, name, required,
    'aria-label': ariaLabel, 'aria-labelledby': ariaLabelledBy, title, onBlur, onFocus, ...rest },
  ref,
) {
  const options = useMemo(() => lireOptions(children), [children])
  const [interne, setInterne] = useState<string>(String(defaultValue ?? options[0]?.value ?? ''))
  const courant = value !== undefined && value !== null ? String(value) : interne
  const choisie = options.find((o) => o.value === courant) ?? options[0]

  const [open, setOpen] = useState(false)
  const [actif, setActif] = useState(-1)
  const [pos, setPos] = useState<{ left: number; top: number; width: number; maxH: number; haut: boolean } | null>(null)
  const btn = useRef<HTMLButtonElement>(null)
  const liste = useRef<HTMLDivElement>(null)
  const frappe = useRef<{ s: string; t: number }>({ s: '', t: 0 })
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, '')
  const listId = `lsel-${uid}`
  const optId = (i: number) => `lsel-${uid}-o${i}`

  const choisir = useCallback((i: number) => {
    const o = options[i]
    if (!o || o.disabled) return
    if (value === undefined) setInterne(o.value)
    if (o.value !== courant) {
      // même forme qu'un événement de <select> : les appelants lisent `e.target.value`
      const cible = { value: o.value, name: name ?? '' }
      onChange?.({ target: cible, currentTarget: cible } as unknown as ChangeEvent<HTMLSelectElement>)
    }
  }, [options, value, courant, name, onChange])

  const placer = useCallback(() => {
    const r = btn.current?.getBoundingClientRect()
    if (!r) return
    const bas = window.innerHeight - r.bottom - 8
    const haut = r.top - 8
    const voulu = Math.min(288, options.length * 30 + 8)
    const enHaut = bas < Math.min(voulu, 160) && haut > bas
    setPos({ left: r.left, top: enHaut ? r.top - 4 : r.bottom + 4, width: Math.max(r.width, 140),
      maxH: Math.max(120, Math.min(288, enHaut ? haut : bas)), haut: enHaut })
  }, [options.length])

  const ouvrir = useCallback((ou?: number) => {
    if (disabled) return
    placer()
    setActif(ou ?? Math.max(0, options.findIndex((o) => o.value === courant)))
    setOpen(true)
  }, [disabled, placer, options, courant])
  const fermer = useCallback((rendreFocus = true) => { setOpen(false); if (rendreFocus) btn.current?.focus() }, [])

  useLayoutEffect(() => { if (open) placer() }, [open, placer])
  useEffect(() => {
    if (!open) return
    const dehors = (e: MouseEvent) => {
      const t = e.target as Node
      if (!btn.current?.contains(t) && !liste.current?.contains(t)) setOpen(false)
    }
    const suivre = (e: Event) => { if (!liste.current?.contains(e.target as Node)) placer() }
    document.addEventListener('mousedown', dehors)
    window.addEventListener('scroll', suivre, true)
    window.addEventListener('resize', placer)
    return () => {
      document.removeEventListener('mousedown', dehors)
      window.removeEventListener('scroll', suivre, true)
      window.removeEventListener('resize', placer)
    }
  }, [open, placer])
  // l'option active reste visible dans le volet
  useEffect(() => {
    if (open && actif >= 0) document.getElementById(optId(actif))?.scrollIntoView?.({ block: 'nearest' })
  }, [open, actif]) // eslint-disable-line react-hooks/exhaustive-deps

  const pas = (de: number, sens: 1 | -1) => {
    let i = de
    for (let k = 0; k < options.length; k++) {
      i += sens
      if (i < 0 || i >= options.length) return de
      if (!options[i].disabled) return i
    }
    return de
  }
  const premier = () => options.findIndex((o) => !o.disabled)
  const dernier = () => { for (let i = options.length - 1; i >= 0; i--) if (!options[i].disabled) return i; return -1 }

  const onKeyDown = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (disabled) return
    const k = e.key
    if (!open) {
      if (k === 'ArrowDown' || k === 'ArrowUp' || k === 'Enter' || k === ' ') { e.preventDefault(); ouvrir(); return }
      if (k === 'Home') { e.preventDefault(); ouvrir(premier()); return }
      if (k === 'End') { e.preventDefault(); ouvrir(dernier()); return }
    } else {
      if (k === 'ArrowDown') { e.preventDefault(); setActif((a) => pas(a, 1)); return }
      if (k === 'ArrowUp') { e.preventDefault(); setActif((a) => pas(a, -1)); return }
      if (k === 'Home') { e.preventDefault(); setActif(premier()); return }
      if (k === 'End') { e.preventDefault(); setActif(dernier()); return }
      if (k === 'PageDown') { e.preventDefault(); setActif((a) => Math.min(dernier(), a + 8)); return }
      if (k === 'PageUp') { e.preventDefault(); setActif((a) => Math.max(premier(), a - 8)); return }
      if (k === 'Enter' || k === ' ') { e.preventDefault(); choisir(actif); fermer(); return }
      if (k === 'Escape') { e.preventDefault(); e.stopPropagation(); fermer(); return }
      if (k === 'Tab') { choisir(actif); fermer(false); return }
    }
    // frappe de lettres : va (et, fermé, choisit) la première option qui commence par la saisie
    if (k.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey && k !== ' ') {
      const now = Date.now()
      frappe.current = { s: (now - frappe.current.t < 700 ? frappe.current.s : '') + k.toLowerCase(), t: now }
      const s = frappe.current.s
      const norm = (x: string) => x.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
      const depart = open ? actif : options.findIndex((o) => o.value === courant)
      const ordre = [...options.keys()].map((j) => (depart + 1 + j + options.length) % options.length)
      const i = ordre.find((j) => !options[j].disabled && norm(options[j].label).startsWith(norm(s)))
      if (i !== undefined) { if (open) setActif(i); else choisir(i) }
    }
  }

  let groupePrec: string | null = null
  return (
    <span className={`relative inline-flex items-center ${wrapClassName}`}>
      <button
        ref={btn} id={id} type="button" role="combobox" disabled={disabled} title={title}
        aria-haspopup="listbox" aria-expanded={open} aria-controls={open ? listId : undefined}
        aria-activedescendant={open && actif >= 0 ? optId(actif) : undefined}
        aria-label={ariaLabel} aria-labelledby={ariaLabelledBy} aria-required={required || undefined}
        data-lselect=""
        onClick={() => (open ? fermer() : ouvrir())}
        onKeyDown={onKeyDown}
        onBlur={onBlur as unknown as FocusEventHandler<HTMLButtonElement>}
        onFocus={onFocus as unknown as FocusEventHandler<HTMLButtonElement>}
        className={`block min-w-0 truncate text-left !pr-9 disabled:cursor-not-allowed disabled:opacity-60 ${className}`}
      >
        {choisie?.label || ' '}
      </button>
      <svg aria-hidden viewBox="0 0 12 12"
        className={`pointer-events-none absolute right-4 top-1/2 h-2.5 w-2.5 -translate-y-1/2 text-txt-mut transition-transform duration-quick ${open ? 'rotate-180' : ''}`}>
        <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.5"
          strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {/* select natif caché : porte valeur, data-* et ref (tests, scripts) — hors clavier et hors lecteur d'écran */}
      <select ref={ref} {...rest} name={name} value={courant} disabled={disabled} tabIndex={-1} aria-hidden
        onChange={(e) => { if (value === undefined) setInterne(e.target.value); onChange?.(e) }}
        className="pointer-events-none absolute h-px w-px overflow-hidden opacity-0" style={{ clip: 'rect(0 0 0 0)' }}>
        {children}
      </select>
      {open && pos && createPortal(
        <div
          ref={liste} id={listId} role="listbox" aria-label={ariaLabel} aria-labelledby={ariaLabelledBy}
          data-lselect-liste=""
          onMouseDown={(e) => e.preventDefault() /* garde le focus sur le déclencheur */}
          className="floating fixed z-[1000] overflow-y-auto p-1 text-[12px]"
          style={{ left: pos.left, width: pos.width, maxHeight: pos.maxH,
            ...(pos.haut ? { bottom: window.innerHeight - pos.top } : { top: pos.top }) }}
        >
          {options.map((o, i) => {
            const entete = o.group !== groupePrec && o.group != null
            groupePrec = o.group
            const sel = o.value === courant
            return (
              <Fragment key={`${o.group ?? ''}|${o.value}|${i}`}>
                {entete && (
                  <div role="presentation" className="px-2.5 pb-0.5 pt-2 font-mono text-[9.5px] uppercase tracking-[0.14em] text-txt-dim">{o.group}</div>
                )}
                <div
                  id={optId(i)} role="option" aria-selected={sel} aria-disabled={o.disabled || undefined}
                  data-lselect-opt={o.value}
                  onMouseEnter={() => !o.disabled && setActif(i)}
                  onClick={() => { if (!o.disabled) { choisir(i); fermer() } }}
                  className={`flex w-full cursor-pointer items-center gap-2 whitespace-nowrap rounded-md px-2.5 py-1.5 text-left transition-colors duration-quick ${o.disabled ? 'cursor-default text-txt-ghost' : sel ? 'text-mint' : 'text-txt'} ${i === actif && !o.disabled ? 'bg-mint/15' : ''}`}
                >
                  <span className="min-w-0 flex-1 truncate">{o.label}</span>
                  {sel && (
                    <svg aria-hidden viewBox="0 0 12 12" className="h-2.5 w-2.5 shrink-0 text-mint">
                      <path d="M2.5 6.5 5 9l4.5-5.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  )}
                </div>
              </Fragment>
            )
          })}
        </div>,
        document.body,
      )}
    </span>
  )
})
