import { useCallback, useEffect, useState } from 'react'

/** Load data on mount and whenever deps change. `reload()` refetches without clearing the screen. */
export function useFetch(fn, deps = []) {
  const [state, setState] = useState({ data: null, loading: true, error: null })

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(async () => {
    setState((s) => ({ ...s, loading: true, error: null }))
    try {
      const data = await fn()
      setState({ data, loading: false, error: null })
    } catch (e) {
      setState((s) => ({ data: s.data, loading: false, error: e.message }))
    }
  }, deps)

  useEffect(() => { run() }, [run])
  return { ...state, reload: run }
}
