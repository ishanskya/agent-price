import { useState, useEffect } from 'react'
import { Rss, LoaderCircle } from 'lucide-react'
import { Button } from '../shared/Button'
import { Offer } from './Offer'
import { failure, useCategoriesQuery, useScanMutation } from './api'

export const DealsCard = () => {
  const {
    data: options,
    isError,
    refetch,
  } = useCategoriesQuery(undefined, { refetchOnMountOrArgChange: true })
  const [scan, { data, isLoading, error, reset }] = useScanMutation()
  const [selected, select] = useState<string[]>([])
  const [cooldown, setCooldown] = useState(0)
  const [next, setNext] = useState<number | null>(null)
  useEffect(() => {
    if (!cooldown) return
    const timer = window.setTimeout(() => setCooldown((n) => n - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [cooldown])
  const run = async (offset: number) => {
    setCooldown(30)
    const response = await scan({ categories: selected, offset })
    if (response.data) setNext(response.data.next_offset)
  }
  const disabled =
    cooldown > 0 ||
    isLoading ||
    !options?.available ||
    !options.categories.length
  return (
    <section aria-label="Deal scanner" className="panel mt-6">
      <div className="flex flex-wrap items-center gap-5 justify-between">
        <div>
          <h2 className="flex items-center gap-3 text-2xl tracking-tight font-semibold">
            <Rss size={22} />
            Deal scanner
          </h2>
          <p className="mt-2 text-sm text-[#50645b]">
            Find up to five advertised USD offers per batch. Each scan may incur
            GPT charges.
          </p>
        </div>
        <div>
          <Button disabled={disabled} onClick={() => run(0)}>
            {isLoading ? (
              <>
                <LoaderCircle size={16} className="animate-spin" />
                Scanning…
              </>
            ) : cooldown ? (
              'Scan again in ' + cooldown + 's'
            ) : (
              'Scan deals'
            )}
          </Button>
        </div>
      </div>
      {isError ? (
        <p role="alert">
          Categories unavailable.{' '}
          <button onClick={() => refetch()} className="underline">
            Retry
          </button>
        </p>
      ) : !options ? (
        <p role="status">Loading categories…</p>
      ) : (
        <>
          <fieldset disabled={isLoading} className="mt-5 flex flex-wrap gap-2">
            <legend className="mb-2 text-sm font-semibold">Categories</legend>
            {['', ...options.categories].map((c) => (
              <button
                key={c}
                aria-pressed={c ? selected.includes(c) : !selected.length}
                onClick={() => {
                  reset()
                  setNext(null)
                  select(
                    !c
                      ? []
                      : selected.includes(c)
                        ? selected.filter((x) => x !== c)
                        : [...selected, c],
                  )
                }}
                className="px-4 py-2 rounded-full text-sm bg-[#eef0eb] aria-pressed:bg-[#12372c] aria-pressed:text-white break-all"
              >
                {c || 'All categories'}
              </button>
            ))}
          </fieldset>
          {!options.available && (
            <p className="mt-3 text-sm">
              Enable Frontier with a GPT model and server key to scan.
            </p>
          )}
          {!options.categories.length && (
            <p>No enabled RSS feeds. Configure them in Admin.</p>
          )}
        </>
      )}
      <div aria-live="polite" className="mt-3 text-sm">
        {error ? (
          <p role="alert">{failure(error)}</p>
        ) : isLoading ? (
          'Reading feeds, selecting offers and checking links…'
        ) : (
          data && (
            <>
              <p>
                Checked {data.feeds_checked} of {data.feeds_total} matching
                feeds.{' '}
                {data.failed_feeds > 0 && `${data.failed_feeds} feeds failed. `}
                {data.skipped_links > 0 &&
                  `${data.skipped_links} links could not be verified. `}
                Prices can change at the source.
              </p>
              {!data.deals.length && (
                <p className="mt-3">
                  {data.failed_feeds === data.feeds_checked
                    ? 'All feeds failed. Retry later or continue if another batch is available.'
                    : 'No qualifying offers in this batch.'}
                </p>
              )}
              <div className="mt-4 grid md:grid-cols-2 gap-4">
                {data.deals.map((deal) => (
                  <div
                    key={deal.source_id}
                    className="rounded-2xl bg-[#f6f6f1] p-5 min-w-0"
                  >
                    <Offer deal={deal} />
                  </div>
                ))}
              </div>
            </>
          )
        )}
      </div>
      {!isLoading && next != null && (
        <button
          className="underline mt-4 font-semibold"
          disabled={disabled}
          onClick={() => run(next)}
        >
          Scan next batch (30 seconds between scans)
        </button>
      )}
    </section>
  )
}
