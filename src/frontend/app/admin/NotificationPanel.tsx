import { useState } from 'react'
import { useInboxQuery, useNotifyMutation, failure } from '../deals/api'
import { Button } from '../shared/Button'
import { Offer } from '../deals/Offer'

export const NotificationPanel = () => {
  const { data, error, refetch, isFetching } = useInboxQuery()
  const [chosen, select] = useState('')
  const [notify, send] = useNotifyMutation()
  const item = data?.items.find(
    (x) => x.scan_id + ':' + x.deal.source_id === chosen,
  )
  return (
    <section className="panel">
      <div className="flex justify-between gap-4 items-center">
        <h2 className="text-2xl font-semibold">Notifications</h2>
        <button
          className="underline"
          disabled={isFetching}
          onClick={() => refetch()}
        >
          Refresh
        </button>
      </div>
      <p className="my-4 text-sm">
        Select one offer scanned in the last 30 minutes. Sending uses GPT to
        write a short message to the server owner’s configured Pushover devices.
        Provider charges may apply.
      </p>
      {error ? (
        <p role="alert">{failure(error)}</p>
      ) : !data ? (
        <p>Loading recent scans…</p>
      ) : (
        <>
          {!data.available && (
            <p>
              Configure Frontier GPT and the Pushover token and user key on the
              server.
            </p>
          )}
          {!data.items.length ? (
            <p>No recent offers. Run Scan deals on the pricing page first.</p>
          ) : (
            <>
              <fieldset disabled={send.isLoading} className="my-5 grid gap-3">
                <legend className="sr-only">Select a deal</legend>
                {data.items.map(({ deal, scan_id, state }) => {
                  const id = scan_id + ':' + deal.source_id
                  return (
                    <div
                      key={id}
                      className="rounded-2xl border border-black/10 p-4"
                    >
                      <label className="inline-flex gap-2 mb-3 text-sm">
                        <input
                          type="radio"
                          name="offer"
                          disabled={!!state}
                          checked={chosen === id}
                          onChange={() => {
                            send.reset()
                            select(id)
                          }}
                        />
                        {state
                          ? 'Delivery attempt · ' + state
                          : 'Select ' + deal.title}
                      </label>
                      <Offer deal={deal} />
                    </div>
                  )
                })}
              </fieldset>
              <Button
                disabled={
                  !item ||
                  !!item.state ||
                  !data.available ||
                  isFetching ||
                  send.isLoading ||
                  send.isSuccess
                }
                onClick={() => {
                  if (item)
                    void notify({
                      scan_id: item.scan_id,
                      source_id: item.deal.source_id,
                    })
                }}
              >
                {send.isLoading
                  ? 'Preparing and sending…'
                  : 'Send notification'}
              </Button>
            </>
          )}
          {send.data?.accepted && (
            <p role="status" className="mt-3">
              Accepted by Pushover. Device delivery is not confirmed.
            </p>
          )}
          {send.error && <p role="alert">{failure(send.error)}</p>}
        </>
      )}
    </section>
  )
}
