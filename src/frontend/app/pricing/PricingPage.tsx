import { DealsCard } from '../deals/DealsCard'
import { useState } from 'react'
import { Camera, Headphones, Mic, Sparkles } from 'lucide-react'
import { useStatusQuery, usePricingOptionsQuery, type Method } from '../api'
import { PriceCard } from './PriceCard'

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
  const { data: options, isError: optionsError } = usePricingOptionsQuery()
  const [text, setText] = useState('')
  const [cleanup, setCleanup] = useState(false)
  const [revision, reset] = useState(0)
  const [pending, setPending] = useState<Method>()
  const busy = !!pending
  const edit = (value: string) => {
    setText(value)
    reset((n) => n + 1)
  }
  return (
    <main className="mx-auto max-w-6xl px-5 py-9 sm:py-12">
      <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">
        Price estimator
      </h1>
      <p className="mt-3 text-[#50645b]">
        Describe one product, then choose how to estimate its price in US
        dollars.
      </p>
      <section className="panel my-6">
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
          className="mt-4 min-h-28 w-full resize-y rounded-xl border border-black/20 p-4 focus:outline-emerald-700"
        />
        <div className="text-right text-xs text-stone-500">
          {text.length} / 4000
        </div>
        <div className="mt-4 mb-3 flex flex-wrap items-center gap-2 text-sm">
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
      </section>
      {isError && (
        <p role="alert">Cannot reach the API. Start the server and reload.</p>
      )}
      {optionsError && (
        <p role="alert">Could not load Frontier and Ensemble availability.</p>
      )}
      {options && !options.frontier && (
        <aside className="mb-5 rounded-2xl border border-black/10 bg-white p-5 text-sm leading-6 break-words">
          <h2 className="font-semibold">Enable Frontier and Ensemble</h2>
          In the server’s root <code>.env</code>, set{' '}
          <code>PRICER_FRONTIER_ENABLED=true</code> and add a valid provider key
          to <code>PRICER_FRONTIER_KEY</code>. Ensemble also requires{' '}
          <code>PRICER_MODE=modal</code>. Restart the API and reload this page.
          Live requests may incur charges.
        </aside>
      )}
      <div key={revision} className="grid gap-4 md:grid-cols-3 items-start">
        {(['specialist', 'frontier', 'ensemble'] as const).map((method) => (
          <PriceCard
            key={method}
            method={method}
            mode={status?.mode}
            options={options}
            text={text.trim()}
            cleanup={cleanup}
            busy={busy}
            setPending={setPending}
          />
        ))}
      </div>
      <DealsCard />
    </main>
  )
}
