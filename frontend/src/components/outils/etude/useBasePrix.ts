import { useCalculEtude } from './useCalculEtude'
import { useQuery } from '@tanstack/react-query'
import { ApiError, getEtudeBasePrix } from '../../../lib/api'
import { retouche, sousSolAConfier, surPlan, type Solution } from './negociation'

export function useBasePrix(actuel?: Solution) {
  const variante = actuel && surPlan(actuel)
  const surfaceRequise = !!variante && sousSolAConfier(variante, actuel?.demande.stationnement)
  const demande = surfaceRequise && actuel ? retouche({ ...actuel.demande, stationnement: 'sous_sol' }, 'parking') : undefined
  const { calculer, attente } = useCalculEtude()
  const recherche = useQuery({
    queryKey: ['etude-base-prix-surface', actuel?.resultat.revision_id, demande],
    enabled: !!demande && !!actuel?.resultat.revision_id,
    staleTime: Infinity, retry: false, refetchOnWindowFocus: false,
    queryFn: async () => {
      const origine = actuel?.resultat.revision_id
      if (!demande || !origine || !actuel) throw new Error('Configuration de surface indisponible.')
      let resultat
      try {
        resultat = await getEtudeBasePrix(origine, actuel.demande)
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 404)) throw e
        resultat = await calculer(demande)
        if (resultat.revision_id) resultat = await getEtudeBasePrix(origine, actuel.demande, resultat.revision_id)
      }
      const plan = resultat.variantes?.find(v => !v.absente && v.role === 'votre_programme')
      if (!plan) return { motif: resultat.message || resultat.verdict || 'Aucun plan en surface disponible.' }
      if (!resultat.revision_id || plan.stationnement?.mode !== 'aerien' ||
          !plan.decision?.coherent || plan.decision.plan !== plan.resume.logements || !(plan.resume.logements > 0)) {
        return { motif: 'Le plan en surface ne fournit pas de décompte vérifiable pour le prix.' }
      }
      return { solution: { demande, resultat, ref: plan.ref } }
    },
  })
  const solution: Solution | undefined = surfaceRequise ? recherche.data?.solution : actuel
  return { surfaceRequise, solution, recherche, attente }
}
