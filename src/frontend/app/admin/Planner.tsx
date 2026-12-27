import { useState, useEffect } from 'react'
import {
  failure,
  useStartPlanMutation,
  useLatestPlanQuery,
  useFeedsQuery,
} from '../deals/api'
import { Button } from '../shared/Button'
import { AgentFlow } from './AgentFlow'

export const Planner = () => {
  const [notify, setNotify] = useState(false)
  const [ids, select] = useState<number[] | null>(null)
  const [launch, { isLoading, error }] = useStartPlanMutation()
  const feeds = useFeedsQuery(undefined, { refetchOnMountOrArgChange: true })
  const [poll, setPoll] = useState(false)
  const latest = useLatestPlanQuery(undefined, {
    pollingInterval: poll ? 1200 : 0,
    refetchOnMountOrArgChange: true,
  })
  useEffect(() => {
    setPoll(latest.data?.state === 'running')
  }, [latest.data])
  const enabled = feeds.data?.filter((f) => f.enabled) ?? []
  const chosen = enabled
    .filter((f, i) => (ids ? ids.includes(f.id) : i < 4))
    .map((f) => f.id)
  const busy = isLoading || latest.data?.state === 'running'
  const unavailable = feeds.isError || latest.isError
  return (
    <div className="grid lg:grid-cols-[minmax(0,1fr)_320px] gap-5 items-start">
      <div className="panel lg:col-start-2 lg:row-start-1 min-w-0">
        <h2 className="text-xl font-semibold">Choose sources</h2>
        <p className="text-sm mt-2">
          Select up to four sources per run to limit paid calls. The scanner
          returns up to five offers.
        </p>
        {unavailable && (
          <button
            className="underline"
            onClick={() => {
              feeds.refetch()
              latest.refetch()
            }}
          >
            Connection lost · refresh status
          </button>
        )}
        {feeds.isLoading ? (
          'Loading sources…'
        ) : !enabled.length ? (
          <p>Enable sources in RSS feeds.</p>
        ) : (
          <fieldset disabled={busy} className="my-4">
            <legend className="text-sm font-semibold">
              {chosen.length} of 4 selected
            </legend>
            <div className="max-h-72 overflow-auto mt-2 space-y-2">
              {enabled.map((f) => {
                const checked = chosen.includes(f.id)
                return (
                  <label
                    key={f.id}
                    className={
                      'flex gap-3 p-3 rounded-xl border items-center ' +
                      (checked
                        ? 'border-green-800 bg-[#eef4e9]'
                        : 'border-black/10')
                    }
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={!checked && chosen.length === 4}
                      onChange={() => {
                        select(
                          checked
                            ? chosen.filter((i) => i !== f.id)
                            : [...chosen, f.id],
                        )
                        setNotify(false)
                      }}
                    />
                    <span className="min-w-0 break-all text-sm">
                      <strong>{f.category}</strong>
                      <span className="block text-xs">
                        {new URL(f.url).hostname}
                      </span>
                    </span>
                  </label>
                )
              })}
            </div>
            <button
              className="underline mt-2 text-xs"
              onClick={() => {
                select([])
                setNotify(false)
              }}
            >
              Clear selection
            </button>
          </fieldset>
        )}
        <p className="text-sm border-t border-black/10 pt-4">
          Minimum saving of $5 and 10% of estimated value. GPT and Modal charges
          apply even in preview. Requires a published index.
        </p>
        <label className="flex items-start gap-2 my-4 text-sm">
          <input
            className="mt-1"
            type="checkbox"
            checked={notify}
            disabled={busy}
            onChange={(e) => setNotify(e.target.checked)}
          />
          Allow one alert to the configured Pushover recipient this run
        </label>
        <Button
          disabled={busy || unavailable || !chosen.length || latest.isLoading}
          onClick={async () => {
            setNotify(false)
            await launch({ notify, source_ids: chosen })
            await latest.refetch()
          }}
        >
          {busy ? 'Running…' : notify ? 'Run and allow alert' : 'Run preview'}
        </Button>
        {error && (
          <p role="alert">{failure(error)} Check status before retrying.</p>
        )}
      </div>
      <AgentFlow run={latest.data} />
    </div>
  )
}
