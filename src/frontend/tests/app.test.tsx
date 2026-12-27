// @vitest-environment jsdom
import { expect, it, vi } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Provider } from 'react-redux'
import { App } from '../app/App'
import { store } from '../app/api'

const plot = vi.hoisted(() => vi.fn().mockResolvedValue(undefined))
const relayout = vi.hoisted(() => vi.fn().mockResolvedValue(undefined))
vi.mock('plotly.js-gl3d-dist-min', () => ({
  default: { newPlot: plot, relayout, purge: vi.fn() },
}))

it('prices with cleanup, gates the library, polls a job and signs out', async () => {
  const user = userEvent.setup()
  vi.stubGlobal('WebGL2RenderingContext', class {})
  let resize: () => void
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(fn: () => void) {
        resize = fn
      }
      observe() {}
      disconnect() {}
    },
  )
  const eye = { x: 0, y: 2, z: 1 }
  plot.mockImplementation(async (element) => {
    element.append(document.createElement('canvas'))
    return {
      on: vi.fn(),
      clientWidth: 600,
      clientHeight: 500,
      _fullLayout: { scene: { _scene: { getCamera: () => ({ eye }) } } },
    }
  })
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(
    {} as WebGL2RenderingContext,
  )
  const fits: number[] = []
  let polls = 0
  let running = false
  let selected = ''
  let built = false
  const credential = crypto.randomUUID()
  const basic = 'Basic ' + btoa('fixture:' + credential)
  vi.stubGlobal(
    'fetch',
    async (input: Request | string, options?: RequestInit) => {
      const request =
        typeof input === 'string'
          ? new Request(location.origin + input, options)
          : input
      const path = new URL(request.url).pathname
      if (path === '/api/status')
        return Response.json({ mode: 'demo', cleanup: true })
      if (path === '/api/estimate') {
        expect(await request.json()).toEqual({
          description: 'mic',
          cleanup: true,
        })
        return Response.json({
          description: 'cleaned',
          amount: 129,
          currency: 'USD',
        })
      }
      expect(request.headers.get('authorization')).toBe(basic)
      const job = {
        action: 'download',
        state: polls >= 1 ? 'complete' : 'running',
        done: 0,
        total: 1,
      }
      if (request.method === 'POST') {
        expect(request.headers.get('x-capstone-admin')).toBe('1')
        const body = await request.json()
        if (path === '/api/admin/projection') {
          fits.push(body.dimensions)
          return Response.json({
            ...body,
            total: 8,
            points: [
              {
                description: 'USB microphone',
                category: 'Audio',
                price: 50,
                coordinates: [1, 2, 3].slice(0, body.dimensions),
              },
            ],
          })
        }
        selected = body.dataset
        if (path === '/api/admin/rebuild') {
          expect(body).toEqual({ dataset: 'full', limit: 8 })
          built = true
        }
        running = true
        return Response.json(job, { status: 202 })
      }
      if (running) polls++
      return Response.json({
        rows: polls > 1 ? 87 : 0,
        limit: 10,
        index: 'missing',
        count: built ? 8 : 0,
        job: running ? job : null,
      })
    },
  )
  render(
    <Provider store={store}>
      <App />
    </Provider>,
  )
  await user.type(screen.getByRole('textbox'), 'mic')
  await user.click(await screen.findByRole('checkbox'))
  await user.click(screen.getByText('Estimate price'))
  await screen.findByText('cleaned')
  await user.click(screen.getByText('Admin'))
  await screen.findByText('Admin sign in')
  expect(screen.queryByText('Download dataset')).toBeNull()
  await user.type(screen.getByLabelText('Username'), 'fixture')
  await user.type(screen.getByLabelText('Password'), credential)
  await user.click(screen.getByText('Sign in'))
  await user.click(await screen.findByText('full'))
  await user.click(await screen.findByText('Download dataset'))
  await waitFor(() => expect(selected).toBe('full'))
  await screen.findByText('Downloaded', {}, { timeout: 5000 })
  await screen.findByText(/Dataset download.*complete/)
  const input = screen.getByLabelText('Training row limit')
  await user.clear(input)
  await user.type(input, '8')
  await user.click(screen.getByText('Build ChromaDB'))
  await waitFor(() => expect(built).toBe(true))
  await screen.findByText('Rebuild ChromaDB')
  expect(screen.getByLabelText('2D').checked).toBe(true)
  expect(fits).toEqual([])
  await user.click(screen.getByText('View plot'))
  await waitFor(() => expect(plot).toHaveBeenCalledTimes(1))
  expect(plot.mock.calls[0][1][0].type).toBe('scatter')
  await user.click(screen.getByLabelText('3D'))
  expect(screen.getByLabelText('2D').checked).toBe(false)
  expect(fits).toEqual([2])
  await user.click(screen.getByText('View plot'))
  await waitFor(() => expect(plot).toHaveBeenCalledTimes(2))
  expect(plot.mock.calls[1][1][0].type).toBe('scatter3d')
  expect(fits).toEqual([2, 3])
  await screen.findByRole('button', { name: 'Rotate left' })
  resize!()
  expect(relayout.mock.lastCall?.[1]['scene.camera'].eye).toEqual(eye)
  await user.click(screen.getByRole('button', { name: 'Rotate left' }))
  expect(relayout.mock.lastCall?.[1]['scene.camera'].eye.x).toBeCloseTo(1)
  await user.click(screen.getByRole('button', { name: 'Reset view' }))
  expect(relayout.mock.lastCall?.[1]['scene.camera'].eye).toEqual(
    plot.mock.calls[1][2].scene.camera.eye,
  )
  const canvas = screen
    .getByLabelText('Product clusters by category')
    .querySelector('canvas')!
  fireEvent(canvas, new Event('webglcontextlost'))
  await screen.findByLabelText('3D product clusters')
  await user.click(screen.getByRole('button', { name: 'Rotate right' }))
  expect(
    screen.getByLabelText('3D product clusters').querySelectorAll('circle'),
  ).toHaveLength(1)
  expect(JSON.stringify(store.getState())).not.toContain(basic)
  expect(JSON.stringify(store.getState())).not.toContain(credential)
  await user.click(screen.getByText('Sign out'))
  await screen.findByText('Admin sign in')
  expect(screen.queryByText('Download dataset')).toBeNull()
  vi.unstubAllGlobals()
}, 10000)
