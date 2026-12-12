import { useCallback, useRef, useState } from 'react'
import { postEtude, type EtudeIn } from '../../../lib/api'

export function useCalculEtude() {
  const suivi = useRef(0)
  const [position, setPosition] = useState<number | null>(null)
  const calculer = useCallback(async (body: EtudeIn) => {
    const numero = ++suivi.current
    setPosition(null)
    try {
      return await postEtude(body, rang => {
        if (suivi.current === numero) setPosition(rang)
      })
    } finally {
      if (suivi.current === numero) setPosition(null)
    }
  }, [])
  const attente = position == null ? null
    : `Une autre étude est en cours de calcul, la vôtre démarre dans quelques instants. Position dans la file : ${position}.`
  return { calculer, attente }
}
