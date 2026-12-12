import { act, renderHook } from '@testing-library/react'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import type { PropsWithChildren } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useFicheFreshness } from './useFicheFreshness'

afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks() })

describe('Actualisation de la fiche', () => {
  it('relit les données actives, invalide les détails repliés et préserve les simulations', async () => {
    vi.useFakeTimers()
    const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } })
    const idu = '97415000BW2027'
    let valeur = 1
    client.setQueryData(['fiche', idu], { valeur })
    client.setQueryData(['profil', idu], { valeur })
    client.setQueryData(['fiche', 'autre'], { valeur })
    client.setQueryData(['faisa-scenario', idu], { valeur })
    const queryFn = vi.fn(async () => ({ valeur }))
    const wrapper = ({ children }: PropsWithChildren) => <QueryClientProvider client={client}>{children}</QueryClientProvider>
    const hook = renderHook(() => {
      const q = useQuery({ queryKey: ['fiche', idu], queryFn })
      useFicheFreshness(idu)
      return q
    }, { wrapper })
    await act(async () => { await vi.advanceTimersByTimeAsync(1) })
    expect(client.getQueryState(['profil', idu])?.isInvalidated).toBe(true)
    expect(client.getQueryState(['fiche', 'autre'])?.isInvalidated).toBe(false)
    expect(client.getQueryState(['faisa-scenario', idu])?.isInvalidated).toBe(false)
    valeur = 2
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000) })
    expect(client.getQueryData(['fiche', idu])).toEqual({ valeur: 2 })
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
    const calls = queryFn.mock.calls.length
    valeur = 3
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000) })
    expect(queryFn).toHaveBeenCalledTimes(calls)
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
    await act(async () => { document.dispatchEvent(new Event('visibilitychange')); await vi.advanceTimersByTimeAsync(1) })
    expect(client.getQueryData(['fiche', idu])).toEqual({ valeur: 3 })
    hook.unmount()
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000) })
    expect(queryFn).toHaveBeenCalledTimes(calls + 1)
    client.clear()
  })
})
