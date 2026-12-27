import { RotateCcw, RotateCw, ZoomIn, ZoomOut, Maximize } from 'lucide-react'
import type { PlotlyHTMLElement } from 'plotly.js'

export const initialEye = () => ({ x: 1.24, y: 1.24, z: 0.92 })
type Eye = ReturnType<typeof initialEye>
type Action = 'left' | 'right' | 'in' | 'out' | 'reset'
type Move = (action: Action) => void

const adjust = (eye: Eye, action: Action): Eye => {
  if (action === 'reset') return initialEye()
  const { x, y, z } = eye
  if (action === 'left' || action === 'right') {
    const angle = ((action === 'left' ? -1 : 1) * Math.PI) / 6
    return {
      x: x * Math.cos(angle) - y * Math.sin(angle),
      y: x * Math.sin(angle) + y * Math.cos(angle),
      z,
    }
  }
  const distance = Math.hypot(x, y, z)
  if (!distance) return initialEye()
  const scale =
    Math.max(0.45, Math.min(6, distance * (action === 'in' ? 0.8 : 1.25))) /
    distance
  return { x: x * scale, y: y * scale, z: z * scale }
}

// Keep the live camera independent of React renders and Plotly's autosize defaults.
export const bindCamera = (
  graph: PlotlyHTMLElement,
  plotly: typeof import('plotly.js'),
  fallback: () => void,
) => {
  let eye = initialEye()
  const remember = (event: unknown) => {
    const next = (event as Record<string, { eye?: Eye }>)['scene.camera']?.eye
    if (next) eye = { ...next }
  }
  graph.on('plotly_relayouting', remember)
  graph.on('plotly_relayout', remember)
  // Touch drags can update WebGL without emitting plotly_relayout.
  // Feature-detect Plotly's scene reader and fall back to the public events.
  const scene = (
    graph as PlotlyHTMLElement & {
      _fullLayout?: {
        scene?: {
          _scene?: {
            getCamera?: () => { eye: Eye }
            glplot?: { oncontextloss?: () => void }
          }
        }
      }
    }
  )._fullLayout?.scene?._scene
  // Plotly also polls GL loss in its render loop, before the DOM event.
  // Hand off to SVG instead of scheduling recovery on a purged canvas.
  if (scene?.glplot?.oncontextloss) scene.glplot.oncontextloss = fallback
  const liveEye = () => scene?.getCamera?.()?.eye ?? eye
  const apply = (resize = false) => {
    const update = {
      ...(resize
        ? { width: graph.clientWidth, height: graph.clientHeight }
        : {}),
      'scene.camera': {
        eye: { ...eye },
        up: { x: 0, y: 0, z: 1 },
        center: { x: 0, y: 0, z: 0 },
      },
    }
    void plotly.relayout(graph, update).catch(fallback)
  }
  const observer = new ResizeObserver(() => {
    if (graph.clientWidth && graph.clientHeight) {
      eye = liveEye()
      apply(true)
    }
  })
  observer.observe(graph)
  const move: Move = (action) => {
    eye = adjust(liveEye(), action)
    apply()
  }
  return { move, disconnect: () => observer.disconnect() }
}

const controls = [
  ['left', 'Rotate left', RotateCcw],
  ['right', 'Rotate right', RotateCw],
  ['in', 'Zoom in', ZoomIn],
  ['out', 'Zoom out', ZoomOut],
  ['reset', 'Reset view', Maximize],
] as const

export const CameraControls = ({ move }: { move: Move }) => (
  <div
    role="group"
    aria-label="3D camera"
    className="mt-4 flex flex-wrap gap-2"
  >
    {controls.map(([action, label, Icon]) => (
      <button
        key={action}
        type="button"
        aria-label={label}
        title={label}
        onClick={() => move(action)}
        className="inline-flex items-center gap-2 rounded-lg bg-[#e6eadf] px-3 py-2.5 font-semibold text-[#12372c] hover:bg-[#c1ef84]"
      >
        <Icon size={18} />
        <span className={action === 'reset' ? '' : 'hidden sm:inline'}>
          {label}
        </span>
      </button>
    ))}
  </div>
)
