import { Planner } from './Planner'
import { FeedManager } from './FeedManager'
import { NotificationPanel } from './NotificationPanel'
import { Visualization } from './Visualization'
import { useState } from 'react'
import { Database, Download, LogOut, RefreshCw } from 'lucide-react'
import {
  type Dataset,
  useLibraryState,
  useLibraryQuery,
  useDownloadMutation,
  useRebuildMutation,
} from '../api'
import { Button } from '../shared/Button'

const number = (n: number) => n.toLocaleString('en-US')
const Library = ({ dataset }: { dataset: Dataset }) => {
  const { data: cached } = useLibraryState(dataset)
  const {
    currentData: data,
    isError,
    refetch,
  } = useLibraryQuery(dataset, {
    pollingInterval: cached?.job?.state === 'running' ? 1500 : 0,
  })
  const [download, down] = useDownloadMutation()
  const [build, index] = useRebuildMutation()
  const [value, setValue] = useState<string>()
  if (isError && !data)
    return (
      <div className="panel" role="alert">
        Status unavailable. Check your connection or sign in again.{' '}
        <button className="underline" onClick={() => refetch()}>
          Retry
        </button>
      </div>
    )
  if (!data) return <p role="status">Checking backend storage…</p>
  const { rows, count, job } = data
  const active = job?.state === 'running'
  const busy = isError || active || down.isLoading || index.isLoading
  const limit = Number(value ?? Math.min(data.limit, rows || data.limit))
  const invalid = !Number.isSafeInteger(limit) || limit < 1 || limit > rows
  const send = (action: 'download' | 'rebuild') => {
    down.reset()
    index.reset()
    if (action === 'download') void download(dataset)
    else void build({ dataset, limit })
  }
  const error = down.error || index.error
  return (
    <div className="grid gap-5">
      {isError && (
        <p role="alert">
          Status refresh failed. Showing previous data.{' '}
          <button className="underline" onClick={() => refetch()}>
            Retry
          </button>
        </p>
      )}
      <section className="grid sm:grid-cols-2 gap-5">
        <article className="panel flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <Download />
            <span className="badge">
              {rows ? 'Downloaded' : 'Not downloaded'}
            </span>
          </div>
          <h2 className="text-xl font-semibold">Training dataset</h2>
          <p className="text-4xl tracking-tight">
            {number(rows)} <span className="text-base">rows</span>
          </p>
          <p className="text-sm mb-auto text-[#55655e]">
            Download the train split of ed-donner/items_{dataset} from Hugging
            Face to backend storage.{' '}
            {dataset === 'full' && 'Full requires more time and disk space.'}
          </p>
          <Button disabled={busy} onClick={() => send('download')}>
            <Download size={18} />
            Download dataset
          </Button>
        </article>
        <article className="panel flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <Database />
            <span className="badge">{data.index}</span>
          </div>
          <h2 className="text-xl font-semibold">ChromaDB index</h2>
          <p className="text-4xl tracking-tight">
            {number(count)} <span className="text-base">vectors</span>
          </p>
          <label className="text-sm">
            Training row limit
            <input
              className="field"
              disabled={!rows || busy}
              type="number"
              min={1}
              max={rows}
              value={value ?? limit}
              onChange={(e) => setValue(e.target.value)}
            />
          </label>
          <p className="text-sm text-[#55655e]">
            {!rows
              ? 'Download the dataset before building.'
              : invalid
                ? 'Enter a whole number from 1 to ' + number(rows) + '.'
                : 'MiniLM · 384 dimensions. Replaces this index after verification.'}
          </p>
          <Button disabled={busy || invalid} onClick={() => send('rebuild')}>
            <RefreshCw size={18} />
            {count ? 'Rebuild' : 'Build'} ChromaDB
          </Button>
        </article>
      </section>
      {error ? (
        <p role="alert" className="panel text-red-800">
          Could not start. Check for another running task and retry.{' '}
          <button className="underline" onClick={() => refetch()}>
            Refresh
          </button>
        </p>
      ) : (
        job && (
          <section role="status" className="ticket rounded-3xl p-6 text-white">
            <div className="flex flex-wrap justify-between gap-2">
              <strong>
                {job.action === 'download' ? 'Dataset download' : 'Index build'}{' '}
                · {job.state}
              </strong>
              {job.total > 0 && (
                <span>
                  {number(job.done)} / {number(job.total)}{' '}
                  {job.action === 'download' ? 'shards' : 'products'}
                </span>
              )}
            </div>
            <p className="mt-2 text-xs break-all">
              Job {job.id} · {job.stage}
            </p>
            {active && (
              <>
                <progress
                  className="w-full mt-4 accent-lime-300"
                  value={job.total ? job.done : undefined}
                  max={job.total || 1}
                />
                <p className="mt-2 text-sm">
                  {!job.total
                    ? 'Preparing files…'
                    : job.done === job.total
                      ? 'Verifying…'
                      : 'Processing…'}{' '}
                  You can leave this page.
                </p>
              </>
            )}
            {job.error && (
              <p className="mt-3">
                {job.error}{' '}
                <button
                  className="underline"
                  disabled={busy || (job.action === 'rebuild' && invalid)}
                  onClick={() => send(job.action)}
                >
                  Retry
                </button>
              </p>
            )}
          </section>
        )
      )}
      <Visualization dataset={dataset} count={count} busy={busy} />
    </div>
  )
}
export const AdminPage = ({ logout }: { logout: () => void }) => {
  const [section, show] = useState('Index')
  const [dataset, select] = useState<Dataset>('lite')
  return (
    <main className="mx-auto max-w-5xl px-5 py-10">
      <div className="flex justify-between items-center gap-3">
        <h1 className="text-3xl sm:text-5xl font-semibold tracking-tight">
          Data library
        </h1>
        <button
          onClick={logout}
          className="flex gap-2 items-center whitespace-nowrap text-sm"
        >
          <LogOut size={16} />
          Sign out
        </button>
      </div>
      <nav
        aria-label="Admin tools"
        className="flex flex-wrap gap-2 mt-6 mb-5 border-b border-black/10"
      >
        {['Index', 'RSS feeds', 'Notifications', 'Planner'].map((name) => (
          <button
            key={name}
            aria-pressed={section === name}
            onClick={() => show(name)}
            className="py-3 px-2 border-b-2 border-transparent aria-pressed:border-emerald-900 aria-pressed:font-bold"
          >
            {name}
          </button>
        ))}
      </nav>
      {section === 'Planner' ? (
        <Planner />
      ) : section === 'RSS feeds' ? (
        <FeedManager />
      ) : section === 'Notifications' ? (
        <NotificationPanel />
      ) : (
        <>
          <div className="my-7 flex items-center gap-3">
            <span>Dataset</span>
            {(['lite', 'full'] as const).map((d) => (
              <button
                key={d}
                aria-pressed={dataset === d}
                onClick={() => select(d)}
                className="capitalize bg-white rounded-full px-6 py-2 aria-pressed:bg-[#12372c] aria-pressed:text-white"
              >
                {d}
              </button>
            ))}
          </div>
          <Library key={dataset} dataset={dataset} />
        </>
      )}
    </main>
  )
}
