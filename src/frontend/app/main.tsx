import { useEffect, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { ArrowRight, Camera, Headphones, Layers, LoaderCircle, Mic, Sparkles, Tag } from 'lucide-react'
import './style.css'

type Status = { mode: 'demo' | 'modal'; cleanup: boolean }
type Estimate = { amount: number; currency: string; description: string }

const examples = [
  { icon: Mic, label: 'Microphone', text: 'HyperX QuadCast USB condenser microphone with a built-in shock mount, pop filter and tap-to-mute sensor. New in box.' },
  { icon: Headphones, label: 'Headphones', text: 'Sony WH-1000XM5 wireless over-ear headphones in black with active noise cancellation and carrying case. Like new.' },
  { icon: Camera, label: 'Camera', text: 'Fujifilm X-T30 II mirrorless camera, silver body with XC 15–45mm kit lens, battery and charger. Lightly used.' },
]

function App() {
  const [status, setStatus] = useState<Status>()
  const [text, setText] = useState('')
  const [cleanup, setCleanup] = useState(false)
  const [result, setResult] = useState<Estimate>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    fetch('/api/status').then(response => {
      if (!response.ok) throw Error()
      return response.json()
    }).then(setStatus).catch(() => setError('Cannot reach the API. Start the server and reload.'))
  }, [])

  function edit(value: string) {
    setText(value)
    setResult(undefined)
    if (status) setError('')
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!status || busy || !text.trim()) return
    setBusy(true)
    setResult(undefined)
    setError('')
    try {
      const response = await fetch('/api/estimate', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ description: text, cleanup }),
      })
      if (!response.ok) throw Error()
      setResult(await response.json())
    } catch {
      setError('Could not estimate this item. Check the API and provider settings, then try again.')
    } finally {
      setBusy(false)
    }
  }

  const demo = status?.mode === 'demo'
  return <>
    <header className="border-b border-black/10">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <div className="flex items-center gap-2 text-xl font-bold tracking-tight"><Layers/> CapStone</div>
        <span className="rounded-full bg-[#e6eadf] px-4 py-2 text-xs font-medium">
          {status ? demo ? 'Demo mode' : 'Modal · Live' : error ? 'Offline' : 'Connecting…'}
        </span>
      </div>
    </header>
    <main className="mx-auto max-w-6xl px-6 py-10 sm:py-16">
      <h1 className="text-5xl font-medium tracking-[-.055em] sm:text-6xl">Price estimator</h1>
      <p className="mt-4 text-lg text-[#55655e]">Describe one product to estimate its price in US dollars.</p>
      <div className="mt-9 grid gap-5 lg:grid-cols-[1.55fr_1fr]">
        <form onSubmit={submit} className="rounded-3xl border border-black/10 bg-white p-6 sm:p-8">
          <div className="flex justify-between">
            <label htmlFor="listing" className="font-semibold">Product description</label>
            <button type="button" disabled={busy || !text} onClick={() => edit('')} className="text-sm underline">Clear</button>
          </div>
          <textarea id="listing" disabled={busy} value={text} maxLength={4000}
            onChange={e => edit(e.target.value)} placeholder="Include the brand, model, features and condition…"
            className="mt-4 min-h-40 w-full resize-y rounded-xl border border-black/20 p-4 focus:outline-emerald-700"/>
          <div className="text-right text-xs text-stone-500">{text.length} / 4000</div>
          <div className="my-5 flex flex-wrap items-center gap-2 text-sm">
            Try
            {examples.map(({icon: Icon, label, text}) =>
              <button key={label} type="button" disabled={busy} onClick={() => edit(text)}
                className="flex items-center gap-2 rounded-full border border-black/15 px-3 py-2 hover:bg-stone-100">
                <Icon size={15}/>{label}
              </button>)}
          </div>
          {status?.cleanup && <label className="mb-5 flex items-center gap-2 text-sm">
            <input type="checkbox" disabled={busy} checked={cleanup}
              onChange={e => { setCleanup(e.target.checked); edit(text) }}/>
            <Sparkles size={16}/> Send to the configured AI for cleanup first
          </label>}
          <button disabled={!status || busy || !text.trim()}
            className="flex w-full items-center justify-center gap-3 rounded-xl bg-[#c1ef84] py-4 font-semibold hover:bg-[#afe366]">
            {busy ? <>Estimating… <LoaderCircle className="animate-spin"/></> : <>Estimate price <ArrowRight size={19}/></>}
          </button>
          {error && <p role="alert" className="mt-4 text-red-800">{error}</p>}
        </form>
        <section aria-live="polite" className="ticket flex min-h-80 flex-col rounded-3xl p-8 text-white">
          <div className="flex items-center justify-between text-sm font-medium">Estimated price <Tag className="text-[#c1ef84]"/></div>
          <div className="my-auto py-10">
            <div className="break-words text-6xl font-medium tracking-tighter">
              {result ? result.amount.toLocaleString('en-US', {style:'currency', currency:result.currency}) : '$ —'}
            </div>
            <p className="mt-3 text-sm text-emerald-100">{busy ? 'Waiting for the estimate…' : result ? 'USD per item' : 'Your estimate will appear here.'}</p>
          </div>
          {result && cleanup && <p className="mb-5 whitespace-pre-line break-words text-sm">{result.description}</p>}
          <p className="border-t border-dashed border-white/30 pt-5 text-sm text-emerald-50">
            {demo ? 'Demo mode always returns $129.00. No pricing model is called.' : status ? 'Fine-tuned Llama 3.2 · Modal GPU. The first request may take a few minutes.' : 'Pricing provider unavailable until connected.'}
          </p>
        </section>
      </div>
    </main>
  </>
}

createRoot(document.getElementById('root')!).render(<App/>)
