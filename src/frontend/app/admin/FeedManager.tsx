import { useState, type FormEvent } from 'react'
import {
  failure,
  useFeedsQuery,
  useWriteFeedMutation,
  useRemoveFeedMutation,
  type Feed,
} from '../deals/api'
import { Button } from '../shared/Button'

const empty = { category: '', url: '', enabled: true }
export const FeedManager = () => {
  const { data, error, refetch } = useFeedsQuery()
  const [draft, set] = useState<Omit<Feed, 'id'> & { id?: number }>(empty)
  const [save, write] = useWriteFeedMutation()
  const [remove, del] = useRemoveFeedMutation()
  const busy = write.isLoading || del.isLoading
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    del.reset()
    const result = await save(draft)
    if (result.data) set(empty)
  }
  const issue = error || write.error || del.error
  return (
    <section className="panel">
      <h2 className="text-2xl font-semibold">RSS feeds</h2>
      <p className="my-3 text-sm">
        Use public HTTPS RSS or Atom links only. Never include passwords,
        private tokens or signed links. Multiple feeds can share a category.
      </p>
      <form
        onSubmit={submit}
        className="grid gap-3 md:grid-cols-[1fr_2fr_auto] items-end"
      >
        <label>
          Category
          <input
            className="field"
            value={draft.category}
            onChange={(e) => set({ ...draft, category: e.target.value })}
            required
            maxLength={60}
          />
        </label>
        <label>
          Feed URL
          <input
            className="field"
            type="url"
            placeholder="https://…"
            value={draft.url}
            required
            maxLength={1500}
            onChange={(e) => set({ ...draft, url: e.target.value })}
          />
        </label>
        <Button disabled={busy}>
          {draft.id ? 'Save changes' : 'Add feed'}
        </Button>
        {draft.id && (
          <button
            type="button"
            className="underline"
            onClick={() => set(empty)}
          >
            Cancel edit
          </button>
        )}
      </form>
      {issue && (
        <p role="alert" className="mt-3 text-red-800">
          {failure(issue)}{' '}
          {error && <button onClick={() => refetch()}>Retry</button>}
        </p>
      )}
      <ul className="mt-6 divide-y divide-black/10">
        {data?.map((f) => (
          <li key={f.id} className="py-4 flex flex-wrap justify-between gap-4">
            <div className="min-w-0">
              <strong>{f.category}</strong>
              <p className="break-all text-sm text-[#50645b]">{f.url}</p>
            </div>
            <div className="flex gap-4 text-sm font-semibold">
              <button
                disabled={busy}
                onClick={() => {
                  del.reset()
                  void save({ ...f, enabled: !f.enabled })
                  if (draft.id === f.id) set(empty)
                }}
              >
                {f.enabled ? 'Disable' : 'Enable'}
              </button>
              <button
                disabled={busy}
                onClick={() => {
                  set(f)
                  write.reset()
                  del.reset()
                }}
              >
                Edit
              </button>
              <button
                className="text-red-800"
                disabled={busy}
                onClick={() => {
                  if (window.confirm('Remove this feed?')) {
                    write.reset()
                    void remove(f.id)
                    if (draft.id === f.id) set(empty)
                  }
                }}
              >
                Remove
              </button>
            </div>
          </li>
        ))}
      </ul>
      {data?.length === 0 && <p>No feeds configured.</p>}
    </section>
  )
}
