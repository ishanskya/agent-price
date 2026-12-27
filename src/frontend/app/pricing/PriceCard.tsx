import { ArrowRight, Layers, LoaderCircle, ScanSearch, Cpu } from 'lucide-react'
import {
  type Method,
  type PricingOptions,
  type Estimate,
  useEstimateMutation,
} from '../api'
import { Button } from '../shared/Button'

const usd = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
})
const pct = (n: number) => Math.round(n * 100) + '%'
const methods = {
  specialist: { name: 'Specialist', icon: Cpu, action: 'Estimate price' },
  frontier: { name: 'Frontier', icon: ScanSearch, action: 'Run Frontier' },
  ensemble: { name: 'Ensemble', icon: Layers, action: 'Run Ensemble' },
}

const Evidence = ({ result }: { result: Estimate }) => (
  <>
    {result.specialist_amount !== undefined &&
      result.frontier_amount !== undefined && (
        <dl className="grid gap-1 border-t border-current/20 pt-3 text-sm">
          <div className="flex justify-between">
            <dt>Specialist · {pct(result.specialist_weight!)}</dt>
            <dd>{usd.format(result.specialist_amount)}</dd>
          </div>
          <div className="flex justify-between">
            <dt>Frontier · {pct(result.frontier_weight!)}</dt>
            <dd>{usd.format(result.frontier_amount)}</dd>
          </div>
        </dl>
      )}
    {result.comparables && (
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-semibold">
          View five comparable products
        </summary>
        <ol className="divide-y divide-current/15">
          {result.comparables.map((item, i) => (
            <li key={i} className="py-3">
              <div className="flex justify-between gap-3 font-medium">
                <span>{item.category.replaceAll('_', ' ')}</span>
                <span>{usd.format(item.price)}</span>
              </div>
              <p className="mt-1 text-xs leading-5 opacity-85">
                {item.description}
              </p>
            </li>
          ))}
        </ol>
      </details>
    )}
  </>
)

type Props = {
  method: Method
  mode?: 'demo' | 'modal'
  options?: PricingOptions
  text: string
  cleanup: boolean
  busy: boolean
  setPending: (value?: Method) => void
}
export const PriceCard = ({
  method,
  mode,
  options,
  text,
  cleanup,
  busy,
  setPending,
}: Props) => {
  const { name, icon: Icon, action } = methods[method]
  const [estimate, { data, isLoading, error }] = useEstimateMutation()
  const detail =
    error && 'data' in error
      ? (error.data as { detail?: unknown })?.detail
      : null
  const enabled = method === 'specialist' ? !!mode : !!options?.[method]
  const demo = method === 'specialist' && mode === 'demo'
  const description =
    method === 'specialist'
      ? demo
        ? 'Fixed $129 example. No pricing model is called.'
        : 'Fine-tuned Llama on Modal. GPU cold starts can take several minutes.'
      : method === 'frontier'
        ? 'Finds five similar products in the ' +
          (options?.dataset === 'full' ? 'Full' : 'Lite') +
          ' index and sends them with your description to the pricing model.'
        : 'Combines ' +
          pct(options?.specialist_weight ?? 0.8) +
          ' Specialist and ' +
          pct(options?.frontier_weight ?? 0.2) +
          ' Frontier. Each run calls both models once.'
  const run = async () => {
    if (busy || !text || !enabled) return
    setPending(method)
    try {
      await estimate({ method, description: text, cleanup })
    } finally {
      setPending()
    }
  }
  return (
    <section
      aria-label={name}
      className={
        'rounded-3xl p-6 min-w-0 break-words ' +
        (method === 'ensemble'
          ? 'ticket text-white'
          : 'border border-black/10 bg-white')
      }
    >
      <div className="flex items-center justify-between gap-2">
        <Icon size={25} />
        <span className="text-xs font-semibold rounded-full border border-current/25 px-3 py-1">
          {!enabled ? 'Unavailable' : demo ? 'Demo' : 'Live · may incur costs'}
        </span>
      </div>
      <h2 className="mt-5 text-2xl font-semibold tracking-tight">{name}</h2>
      <p className="mt-2 text-sm leading-5 md:min-h-28 lg:min-h-20 opacity-85">
        {description}
      </p>
      <div
        aria-live="polite"
        className="py-5 text-4xl tracking-tight tabular-nums"
      >
        {isLoading ? 'Estimating…' : data ? usd.format(data.amount) : '—'}
      </div>
      <Button disabled={!enabled || busy || !text} onClick={run}>
        {isLoading ? (
          <LoaderCircle className="animate-spin" />
        ) : (
          <>
            {action}
            <ArrowRight size={18} />
          </>
        )}
      </Button>
      {!enabled && method !== 'specialist' && options && (
        <p className="mt-3 text-sm">
          {method === 'ensemble'
            ? mode === 'modal'
              ? 'Requires Frontier to be enabled.'
              : 'Set PRICER_MODE=modal and enable Frontier. Restart the API and reload.'
            : 'Frontier is off or its server key is missing.'}
        </p>
      )}
      {error && (
        <p role="alert" className="mt-3 text-sm">
          {typeof detail === 'string'
            ? detail
            : 'Estimate failed. Check the API and configured providers.'}
        </p>
      )}
      {data && !isLoading && (
        <div className="mt-4">
          {cleanup && (
            <p className="mb-3 whitespace-pre-line text-sm">
              {data.description}
            </p>
          )}
          <Evidence result={data} />
        </div>
      )}
    </section>
  )
}
