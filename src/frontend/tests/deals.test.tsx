// @vitest-environment jsdom
import { expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Provider } from 'react-redux'
import { App } from '../app/App'
import { store } from '../app/api'

it('scans a category publicly and only sends an explicit selection from Admin', async () => {
  const user = userEvent.setup()
  const deal = {
    source_id: '1-0',
    category: 'Photo',
    title: 'Camera lens',
    description: 'Prime lens',
    cents: 4995,
    url: 'https://example.org/lens',
  }
  const feed = {
    category: 'Photo',
    id: 1,
    enabled: true,
    url: 'https://example.org/feed',
  }
  let sent = 0,
    scans = 0
  const key = crypto.randomUUID()
  vi.stubGlobal(
    'fetch',
    async (input: Request | string, options?: RequestInit) => {
      const request =
        typeof input === 'string'
          ? new Request(location.origin + input, options)
          : input
      const path = new URL(request.url).pathname
      if (path.startsWith('/api/admin/')) {
        expect(request.headers.get('authorization')).toBe(
          'Basic ' + btoa('fixture:' + key),
        )
        if (request.method !== 'GET')
          expect(request.headers.get('x-capstone-admin')).toBe('1')
      } else expect(request.headers.has('authorization')).toBe(false)
      switch (path) {
        case '/api/status':
          return Response.json({ mode: 'demo', cleanup: false })
        case '/api/pricing/options':
          return Response.json({
            frontier: true,
            ensemble: false,
            dataset: 'lite',
          })
        case '/api/deals/categories':
          return Response.json({
            categories: ['Photo', 'Audio'],
            available: true,
          })
        case '/api/deals/scan':
          expect(request.headers.get('x-capstone-scan')).toBe('1')
          expect(await request.json()).toEqual({
            categories: ['Photo'],
            offset: 0,
          })
          scans++
          return Response.json({
            deals: [deal],
            feeds_checked: 2,
            feeds_total: 2,
            failed_feeds: 1,
            skipped_links: 0,
            next_offset: null,
          })
        case '/api/admin/status':
          return Response.json({
            rows: 0,
            count: 0,
            limit: 10,
            index: 'missing',
            job: null,
          })
        case '/api/admin/feeds':
          return Response.json([feed])
        case '/api/admin/feeds/1':
          expect((await request.json()).enabled).toBe(false)
          feed.enabled = false
          return Response.json(feed)
        case '/api/admin/deals':
          return Response.json({
            available: true,
            items: [{ deal, scan_id: 'scan', state: sent ? 'accepted' : null }],
          })
        case '/api/admin/deals/notify':
          expect(await request.json()).toEqual({
            scan_id: 'scan',
            source_id: '1-0',
          })
          sent++
          return Response.json({ accepted: true })
        default:
          throw Error('Unexpected route')
      }
    },
  )
  render(
    <Provider store={store}>
      <App />
    </Provider>,
  )
  await user.click(await screen.findByText('Photo'))
  expect(scans).toBe(0)
  await user.click(screen.getByText('Scan deals'))
  await screen.findByText('$49.95')
  expect(
    screen
      .getByRole('link', { name: 'View original offer' })
      .getAttribute('href'),
  ).toBe(deal.url)
  expect(screen.queryByText('Send notification')).toBeNull()
  expect(sent).toBe(0)
  await user.click(screen.getByText('Admin'))
  await user.type(await screen.findByLabelText('Username'), 'fixture')
  await user.type(screen.getByLabelText('Password'), key)
  await user.click(screen.getByText('Sign in'))
  await user.click(await screen.findByText('RSS feeds'))
  await user.click(await screen.findByText('Disable'))
  await screen.findByText('Enable')
  await user.click(screen.getByText('Notifications'))
  const send = await screen.findByRole('button', { name: 'Send notification' })
  expect(send.hasAttribute('disabled')).toBe(true)
  await user.click(screen.getByRole('radio', { name: 'Select Camera lens' }))
  expect(sent).toBe(0)
  await user.click(send)
  await screen.findByText(/Accepted by Pushover/)
  await waitFor(() => expect(send.hasAttribute('disabled')).toBe(true))
  expect(sent).toBe(1)
  expect(scans).toBe(1)
  vi.unstubAllGlobals()
})
