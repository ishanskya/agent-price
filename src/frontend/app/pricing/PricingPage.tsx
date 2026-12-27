import { useState, type FormEvent } from 'react'
import {
  ArrowRight,
  Camera,
  Headphones,
  LoaderCircle,
  Mic,
  Sparkles,
  Tag,
} from 'lucide-react'
import { useStatusQuery, useEstimateMutation } from '../api'

const examples = [
  {
    icon: Mic,
    label: 'Microphone',
    text: 'HyperX QuadCast USB condenser microphone with a built-in shock mount, pop filter and tap-to-mute sensor. New in box.',
  },
  {
    icon: Headphones,
    label: 'Headphones',
    text: 'Sony WH-1000XM5 wireless over-ear headphones in black with active noise cancellation and carrying case. Like new.',
  },
  {
    icon: Camera,
    label: 'Camera',
    text: 'Fujifilm X-T30 II mirrorless camera, silver body with XC 15–45mm kit lens, battery and charger. Lightly used.',
  },
]

export const PricingPage = () => {
  const { data: status, isError } = useStatusQuery()
  const [estimate, { data: result, isLoading: busy, isError: failed, reset }] =
    useEstimateMutation()
  const [text, setText] = useState('')
  const [cleanup, setCleanup] = useState(false)
  const error = isError
    ? 'Cannot reach the API. Start the server and reload.'
    : failed
      ? 'Could not estimate this item. Check the API and provider settings, then try again.'
      : ''
  const edit = (value: string) => {
    setText(value)
    reset()
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (status && !busy && text.trim())
      void estimate({ description: text, cleanup })
  }
  const demo = status?.mode === 'demo'
  return (
    <main className="mx-auto max-w-6xl px-5 py-10 sm:py-16">
      <h1 className="text-5xl font-medium tracking-[-.055em] sm:text-6xl">
        Price estimator
      </h1>
      <p className="mt-4 text-lg text-[#55655e]">
        Describe one product to estimate its price in US dollars.
      </p>
      <div className="mt-9 grid gap-5 lg:grid-cols-[1.55fr_1fr]">
        <form
          onSubmit={submit}
          className="rounded-3xl border border-black/10 bg-white p-6 sm:p-8"
        >
          <div className="flex justify-between">
            <label htmlFor="listing" className="font-semibold">
              Product description
            </label>
            <button
              type="button"
              disabled={busy || !text}
              onClick={() => edit('')}
              className="text-sm underline"
            >
              Clear
            </button>
          </div>
          <textarea
            id="listing"
            disabled={busy}
            value={text}
            maxLength={4000}
            onChange={(e) => edit(e.target.value)}
            placeholder="Include the brand, model, features and condition…"
            className="mt-4 min-h-40 w-full resize-y rounded-xl border border-black/20 p-4 focus:outline-emerald-700"
          />
          <div className="text-right text-xs text-stone-500">
            {text.length} / 4000
          </div>
          <div className="my-5 flex flex-wrap items-center gap-2 text-sm">
            Try
            {examples.map(({ icon: Icon, label, text }) => (
              <button
                key={label}
                type="button"
                disabled={busy}
                onClick={() => edit(text)}
                className="flex items-center gap-2 rounded-full border border-black/15 px-3 py-2 hover:bg-stone-100"
              >
                <Icon size={15} />
                {label}
              </button>
            ))}
          </div>
          {status?.cleanup && (
            <label className="mb-5 flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                disabled={busy}
                checked={cleanup}
                onChange={(e) => {
                  setCleanup(e.target.checked)
                  edit(text)
                }}
              />
              <Sparkles size={16} /> Send to the configured AI for cleanup first
            </label>
          )}
          <button
            disabled={!status || busy || !text.trim()}
            className="flex w-full items-center justify-center gap-3 rounded-xl bg-[#c1ef84] py-4 font-semibold hover:bg-[#afe366]"
          >
            {busy ? (
              <>
                Estimating… <LoaderCircle className="animate-spin" />
              </>
            ) : (
              <>
                Estimate price <ArrowRight size={19} />
              </>
            )}
          </button>
          {error && (
            <p role="alert" className="mt-4 text-red-800">
              {error}
            </p>
          )}
        </form>
        <section
          aria-live="polite"
          className="ticket flex min-h-80 flex-col rounded-3xl p-8 text-white"
        >
          <div className="flex items-center justify-between text-sm font-medium">
            Estimated price <Tag className="text-[#c1ef84]" />
          </div>
          <div className="my-auto py-10">
            <div className="break-words text-6xl font-medium tracking-tighter">
              {result
                ? result.amount.toLocaleString('en-US', {
                    style: 'currency',
                    currency: result.currency,
                  })
                : '$ —'}
            </div>
            <p className="mt-3 text-sm text-emerald-100">
              {busy
                ? 'Waiting for the estimate…'
                : result
                  ? 'USD per item'
                  : 'Your estimate will appear here.'}
            </p>
          </div>
          {result && cleanup && (
            <p className="mb-5 whitespace-pre-line break-words text-sm">
              {result.description}
            </p>
          )}
          <p className="border-t border-dashed border-white/30 pt-5 text-sm text-emerald-50">
            {demo
              ? 'Demo mode always returns $129.00. No pricing model is called.'
              : status
                ? 'Fine-tuned Llama 3.2 · Modal GPU. The first request may take a few minutes.'
                : 'Pricing provider unavailable until connected.'}
          </p>
        </section>
      </div>
    </main>
  )
}
