import { SoftwareScene } from './SoftwareScene'
import { useEffect, useRef, useState } from 'react'
import type { Data } from 'plotly.js'
import { ChartScatter, LoaderCircle } from 'lucide-react'
import {
  type Dataset,
  type Dimensions,
  type Projection,
  useProjectionMutation,
} from '../api'
import { bindCamera, CameraControls, initialEye } from './CameraControls'
import { Button } from '../shared/Button'

const colors = [
  '#007663',
  '#d75425',
  '#4c5ace',
  '#aa347a',
  '#297da1',
  '#a07404',
  '#753db8',
  '#68842a',
]
const escapeText = (s: string) =>
  s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
const tracesFor = ({ points, dimensions }: Projection): Data[] => {
  const categories = [...new Set(points.map((p) => p.category))].sort()
  return categories.map((category, i) => {
    const group = points.filter((p) => p.category === category)
    const axis = (n: number) => group.map((p) => p.coordinates[n])
    return {
      type: dimensions === 3 ? 'scatter3d' : 'scatter',
      mode: 'markers',
      name: escapeText(category),
      x: axis(0),
      y: axis(1),
      ...(dimensions === 3 ? { z: axis(2) } : {}),
      marker: {
        size: dimensions === 3 ? 4 : 8,
        opacity: 0.84,
        color: colors[i % colors.length],
      },
      text: group.map(
        (p) =>
          '<b>' +
          escapeText(category) +
          ' · $' +
          p.price.toFixed(2) +
          '</b><br>' +
          escapeText(p.description.replace(/\s+/g, ' ').slice(0, 180)).replace(
            /(.{1,36})(?: |$)/g,
            '$1<br>',
          ),
      ),
      hovertemplate: '%{text}<extra></extra>',
    }
  })
}

const Chart = ({ projection }: { projection: Projection }) => {
  const host = useRef<HTMLDivElement>(null)
  const three = projection.dimensions === 3
  const [camera, setCamera] = useState<ReturnType<typeof bindCamera>>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    if (failed) return
    const element = host.current!
    const fallback = () => setFailed(true)
    // We replace the entire scene. Plotly must not schedule a recovery on
    // the discarded canvas after purge has destroyed its GL state.
    const lost = (event: Event) => {
      event.stopPropagation()
      fallback()
    }
    if (three) element.addEventListener('webglcontextlost', lost, true)
    let cancelled = false
    let cleanup = () => {}
    const draw = async () => {
      const { default: Plotly } = await import('plotly.js-gl3d-dist-min')
      if (cancelled) return
      if (three && !window.WebGL2RenderingContext)
        throw Error('WebGL unavailable')
      const axis = {
        showticklabels: false,
        zeroline: false,
        gridcolor: '#e6ede8',
        title: { text: '' },
      }
      cleanup = () => Plotly.purge(element)
      const graph = await Plotly.newPlot(
        element,
        tracesFor(projection),
        {
          autosize: !three,
          ...(three
            ? {
                width: element.clientWidth,
                height: element.clientHeight,
                uirevision: 'product-view',
              }
            : {}),
          margin: { l: 8, r: 8, b: 8, t: three ? 8 : 36 },
          showlegend: true,
          legend: { orientation: 'h', x: 0, y: -0.04, font: { size: 11 } },
          hoverlabel: {
            align: 'left',
            bgcolor: '#12372c',
            font: { color: 'white' },
          },
          ...(three
            ? {
                scene: {
                  dragmode: 'turntable',
                  aspectmode: 'cube',
                  camera: { eye: initialEye() },
                  xaxis: axis,
                  yaxis: axis,
                  zaxis: axis,
                },
              }
            : { dragmode: 'pan', xaxis: axis, yaxis: axis }),
        },
        {
          responsive: !three,
          displaylogo: false,
          scrollZoom: true,
          displayModeBar: !three,
        },
      )
      if (three && !cancelled) {
        if (!element.querySelector('canvas')) throw Error('No 3D canvas')
        const binding = bindCamera(graph, Plotly, fallback)
        cleanup = () => {
          binding.disconnect()
          Plotly.purge(element)
        }
        setCamera(binding)
      }
    }
    draw().catch(() => {
      if (!cancelled) setFailed(true)
    })
    return () => {
      cancelled = true
      element.removeEventListener('webglcontextlost', lost, true)
      cleanup()
    }
  }, [projection, three, failed])
  if (failed && three)
    return <SoftwareScene projection={projection} colors={colors} />
  return failed ? (
    <p role="alert">Chart unavailable. Retry or use 2D if WebGL is disabled.</p>
  ) : (
    <>
      {three && (
        <div className="flex flex-wrap gap-x-4 items-baseline">
          {camera && <CameraControls move={camera.move} />}
          <button
            type="button"
            className="underline mt-3"
            onClick={() => setFailed(true)}
          >
            Use compatibility view
          </button>
        </div>
      )}
      <div
        aria-label="Product clusters by category"
        ref={host}
        className={
          three
            ? 'product-scene w-full min-w-0 h-[clamp(480px,70svh,680px)]'
            : 'w-full h-[570px] sm:h-[520px]'
        }
      />
    </>
  )
}

export const Visualization = ({
  dataset,
  count,
  busy,
}: {
  dataset: Dataset
  count: number
  busy: boolean
}) => {
  const [dimensions, select] = useState<Dimensions>(2)
  const [view, { data, isLoading, error, reset }] = useProjectionMutation()
  const message =
    error && 'data' in error
      ? (error.data as { detail?: unknown })?.detail
      : null
  return (
    <section className="panel min-w-0" aria-label="Embedding visualization">
      <div className="flex flex-wrap gap-5 justify-between items-center">
        <div>
          <h2 className="text-xl font-semibold flex gap-2 items-center">
            <ChartScatter />
            Product clusters
          </h2>
          <p className="text-sm text-[#55655e] mt-2">
            t-SNE · {dataset === 'lite' ? 'Lite' : 'Full'} · up to 600 stored
            embeddings
          </p>
        </div>
        <div className="flex flex-wrap gap-4 items-center">
          <fieldset disabled={isLoading} className="flex gap-3">
            <legend className="sr-only">Projection dimensions</legend>
            {([2, 3] as const).map((d) => (
              <label className="flex gap-2 items-center font-semibold" key={d}>
                <input
                  type="radio"
                  className="accent-[#12372c]"
                  name="dimensions"
                  checked={dimensions === d}
                  onChange={() => {
                    reset()
                    select(d)
                  }}
                />
                {d}D
              </label>
            ))}
          </fieldset>
          <div>
            <Button
              disabled={busy || count < 3 || isLoading}
              onClick={() => void view({ dataset, dimensions })}
            >
              {isLoading ? (
                <>
                  <LoaderCircle className="animate-spin" size={16} />
                  Projecting…
                </>
              ) : error ? (
                'Retry plot'
              ) : (
                'View plot'
              )}
            </Button>
          </div>
        </div>
      </div>
      <div className="mt-5 text-sm text-[#55655e]" aria-live="polite">
        {!data && count < 3 ? (
          'Build a complete index with at least three products to visualize it.'
        ) : isLoading ? (
          'Fitting t-SNE to the saved vectors. This may take a few seconds.'
        ) : error ? (
          <p role="alert" className="text-red-800">
            {typeof message === 'string'
              ? message
              : 'Could not load this projection. Check the index and retry.'}
          </p>
        ) : data ? (
          <>
            <p>
              <strong>
                {data.points.length.toLocaleString()} of{' '}
                {data.total.toLocaleString()} products at projection time
              </strong>{' '}
              · Drag to {dimensions === 3 ? 'rotate' : 'pan'}, scroll to zoom.
              Hover for product details or click a category to hide it.
            </p>
            <Chart projection={data} />
            <p>
              Nearby points suggest similar descriptions. Axes and distances
              between clusters have no fixed meaning.
            </p>
          </>
        ) : (
          'Choose a dimension and select View plot. Each view uses the same sample.'
        )}
      </div>
    </section>
  )
}
