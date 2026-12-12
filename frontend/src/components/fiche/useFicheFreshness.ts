import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'

const DONNEES_PARCELLE = new Set([
  'fiche', 'exposition', 'bilan', 'gabarit', 'o5', 'mon-secteur',
  'parcelle-permis', 'parcelle-titulaires', 'profil', 'equip',
  'etude-zone-fiche', 'score-v2', 'anti-fiche', 'mode-b',
])

/** Rafraîchit ensemble les données publiques de la fiche visible, sans toucher
 * aux saisies de projet ou aux simulations de l'utilisateur. Les détails repliés
 * sont marqués périmés et seront relus à leur prochaine ouverture. */
export function useFicheFreshness(idu: string) {
  const client = useQueryClient()
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === 'hidden') return
      void client.invalidateQueries({
        predicate: q => q.queryKey[1] === idu && DONNEES_PARCELLE.has(String(q.queryKey[0])),
        refetchType: 'active',
      }, { cancelRefetch: false })
    }
    refresh()
    const timer = window.setInterval(refresh, 60_000)
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('focus', refresh)
    window.addEventListener('online', refresh)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
      window.removeEventListener('focus', refresh)
      window.removeEventListener('online', refresh)
    }
  }, [client, idu])
}
