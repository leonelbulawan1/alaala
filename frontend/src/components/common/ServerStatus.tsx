import { useEffect, useState } from 'react'
import { Loader2 } from 'lucide-react'
import { api } from '../../services/api'

/**
 * Free hosting puts the API to sleep when idle. Ping it as soon as the app opens; if it
 * takes more than a moment, say so, instead of leaving people looking at a stuck page.
 */
export function ServerStatus() {
  const [state, setState] = useState<'checking' | 'slow' | 'ok' | 'down'>('checking')
  useEffect(() => {
    let done = false
    const t = setTimeout(() => { if (!done) setState('slow') }, 2500)
    api('/api/health', { timeoutMs: 75_000 })
      .then(() => setState('ok'))
      .catch(() => setState('down'))
      .finally(() => { done = true; clearTimeout(t) })
    return () => clearTimeout(t)
  }, [])
  if (state === 'checking' || state === 'ok') return null
  return (
    <div role="status" className="fixed inset-x-3 bottom-3 z-50 mx-auto flex max-w-md items-center gap-3 rounded-xl border border-line bg-white px-4 py-3 text-[13.5px] shadow-lg sm:inset-x-auto sm:right-4">
      {state === 'slow' ? (
        <><Loader2 className="size-4 shrink-0 animate-spin text-wine-600" /><span>Waking up the server… Free hosting sleeps when idle; this takes up to a minute the first time.</span></>
      ) : (
        <><span className="size-2 shrink-0 rounded-full bg-bad" /><span className="flex-1">The server is not responding.</span><button className="font-medium text-wine-700 underline" onClick={() => window.location.reload()}>Retry</button></>
      )}
    </div>
  )
}
