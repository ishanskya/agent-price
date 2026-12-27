import {
  BrainCircuit,
  Radar,
  Layers,
  Database,
  Cpu,
  Bell,
  Clock3,
} from 'lucide-react'
import type { Run } from '../deals/api'
import { Offer } from '../deals/Offer'

const agents = {
  Planning: [
    BrainCircuit,
    'GPT orchestrates tool calls from your source selection. Each result returns to the planner to choose the next tool.',
  ],
  Scanner: [
    Radar,
    'Extracts RSS offers → GPT selects products → verified links and advertised prices.',
  ],
  Ensemble: [
    Layers,
    'Combines 20% Frontier and 80% Specialist for each offer → estimated value and potential savings.',
  ],
  Frontier: [Database, 'Retrieval-augmented generation (RAG)'],
  Specialist: [
    Cpu,
    'Product description → fine-tuned Llama on Modal → independent price estimate.',
  ],
  Messaging: [
    Bell,
    'GPT writes a message about the winner → Pushover returns acceptance status. Admin approval required.',
  ],
} as const
type Name = keyof typeof agents
const seconds = (value: number) => Math.max(0, Math.floor(value)) + 's'
export const AgentFlow = ({ run }: { run?: Run | null }) => {
  const events = run?.events ?? []
  const last = events.at(-1)
  const running = run?.state === 'running'
  const order = {
    Planning: '01',
    Scanner: '02',
    Ensemble: '03',
    Frontier: '03a',
    Specialist: '03b',
    Messaging: '05',
  }
  const node = (name: Name) => {
    const [Icon, label] = agents[name]
    const event = [...events].reverse().find((e) => e.agent === name)
    let state = event?.state ?? 'waiting'
    if (name === 'Planning' && run) state = running ? 'active' : run.state
    if (!running && run && ['waiting', 'active'].includes(state))
      state = state === 'active' ? 'failed' : 'skipped'
    const active = state === 'active'
    return (
      <div
        className={
          'rounded-2xl p-3 md:p-4 border transition-colors ' +
          (active
            ? 'border-[#92cc59] bg-[#e1f6c7]'
            : state === 'failed'
              ? 'border-red-300 bg-red-50'
              : 'border-black/10 bg-white')
        }
      >
        <div className="flex items-center gap-2 flex-wrap">
          <Icon size={19} />
          <strong className="text-sm">
            {order[name]} · {name} Agent
          </strong>
          <span className="ml-auto flex items-center gap-1 text-xs capitalize">
            {active && (
              <span className="motion-safe:animate-pulse w-2 h-2 bg-green-700 rounded-full" />
            )}
            {state}
          </span>
        </div>
        <p className="text-sm leading-5 mt-2 text-[#50645b]">{label}</p>
        {name === 'Frontier' && (
          <ol className="mt-1 list-decimal pl-5 text-sm leading-5">
            <li>MiniLM turns the description into a vector.</li>
            <li>
              Chroma retrieves five similar product summaries (chunks) with
              price and category metadata.
            </li>
            <li>GPT uses that context to estimate the price.</li>
          </ol>
        )}
      </div>
    )
  }
  const result = run?.result
  return (
    <div className="min-w-0 space-y-4">
      <section className="rounded-3xl bg-[#10382f] p-4 md:p-6">
        <div className="flex justify-between items-center text-white mb-4">
          <h2 className="font-semibold text-xl">Agent workflow</h2>
          <span className="flex items-center gap-2 text-sm">
            <Clock3 size={15} />
            {run
              ? seconds((run.ended ?? Date.now() / 1000) - run.started)
              : 'Ready'}
          </span>
        </div>
        {node('Planning')}
        <div className="mx-auto h-4 w-px bg-white/50" />
        <div className="grid gap-3">
          {node('Scanner')}
          <div className="rounded-2xl bg-white/15 p-2 grid gap-2">
            {node('Ensemble')}
            <div className="grid md:grid-cols-2 gap-2 pl-3 border-l border-white/50">
              {node('Frontier')}
              {node('Specialist')}
            </div>
          </div>
          <p className="text-white text-sm px-2">
            <strong>04 · Return to Planning Agent</strong> · Compare savings and
            verify the winner. Preview stops here. Only an authorized run can
            request one alert.
          </p>
          {node('Messaging')}
        </div>
        <p className="text-sm text-white mt-4 break-words" role="status">
          {running
            ? last?.detail
            : run
              ? run.state === 'failed'
                ? 'Run stopped'
                : 'Run complete'
              : 'Choose sources to begin. Preview skips delivery.'}
        </p>
      </section>
      {run && (
        <section className="panel">
          <div className="flex flex-wrap justify-between gap-2 mb-3">
            <h3 className="font-semibold text-lg">
              {running ? 'Live activity' : 'Latest run'}
            </h3>
            <span className="badge">
              {run.notify ? 'Alert authorized' : 'Preview'}
            </span>
          </div>
          <p className="text-sm mb-4 break-words">{run.sources.join(' · ')}</p>
          {run.error && (
            <p role="alert" className="text-red-800">
              {run.error} Check Notifications before retrying.
            </p>
          )}
          {result && (
            <div className="rounded-xl bg-[#eef4e9] p-4 mb-5">
              {result.deal ? (
                <>
                  <Offer deal={result.deal} />
                  <div className="my-3 flex gap-4 flex-wrap text-lg font-semibold">
                    <span>
                      Estimate ${(result.estimated! / 100).toFixed(2)}
                    </span>
                    <span>
                      Potential savings ${(result.savings! / 100).toFixed(2)}
                    </span>
                  </div>
                </>
              ) : (
                <p>No new offer met the savings threshold.</p>
              )}
              <p className="text-sm">
                {result.count} priced · {result.failed} failed sources
              </p>
              <p className="font-semibold">Pushover: {result.notification}</p>
            </div>
          )}
          <h4 className="font-semibold">Handoff timeline</h4>
          <ol className="mt-3 divide-y divide-black/10 text-sm">
            {events.map((e, i) => (
              <li key={i} className="flex gap-3 py-3">
                <span className="tabular-nums text-[#50645b] w-12 shrink-0">
                  +{seconds(e.at - run.started)}
                </span>
                <div className="min-w-0 break-words">
                  <strong>{e.agent} Agent</strong> · {e.state}
                  <p>{e.detail}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  )
}
