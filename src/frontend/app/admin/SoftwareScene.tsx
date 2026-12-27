import { useMemo, useRef, useState } from 'react'
import type { Projection } from '../api'
import { CameraControls } from './CameraControls'

const home = { yaw: 0.55, pitch: 0.35, zoom: 1 }
const clamp = (x: number) => Math.min(5, Math.max(0.35, x))

// Orthographic projection of the same 3D fit, with depth-sorted SVG markers.
export const SoftwareScene = ({
  projection,
  colors,
}: {
  projection: Projection
  colors: string[]
}) => {
  const [camera, set] = useState(home)
  const [hidden, hide] = useState<string[]>([])
  const [hover, pick] = useState<number>()
  const drag = useRef<{ x: number; y: number } | null>(null)
  const { points } = projection
  const { categories, center, scale } = useMemo(() => {
    const categories = [...new Set(points.map((p) => p.category))].sort()
    const center = [0, 1, 2].map((i) => {
      const axis = points.map((p) => p.coordinates[i])
      return (Math.max(...axis) + Math.min(...axis)) / 2
    })
    const radius = Math.max(
      ...points.map((p) =>
        Math.hypot(...p.coordinates.map((v, i) => v - center[i])),
      ),
    )
    return { categories, center, scale: 215 / (radius || 1) }
  }, [points])
  const { yaw, pitch, zoom } = camera
  const projected = points
    .map(({ coordinates, category }, i) => {
      const [x, y, z] = coordinates.map(
        (v, j) => (v - center[j]) * scale * zoom,
      )
      const u = x * Math.cos(yaw) - y * Math.sin(yaw)
      const v = x * Math.sin(yaw) + y * Math.cos(yaw)
      return {
        i,
        category,
        x: u,
        y: v * Math.sin(pitch) - z * Math.cos(pitch),
        depth: v * Math.cos(pitch) + z * Math.sin(pitch),
      }
    })
    .sort((a, b) => a.depth - b.depth)
  const color = (category: string) =>
    colors[categories.indexOf(category) % colors.length]
  const detail = hover === undefined ? null : points[hover]
  return (
    <>
      <p className="mt-3">Compatibility view · Interactive 3D without WebGL</p>
      <CameraControls
        move={(action) =>
          set((c) =>
            action === 'reset'
              ? home
              : action === 'left' || action === 'right'
                ? {
                    ...c,
                    yaw: c.yaw + ((action === 'left' ? -1 : 1) * Math.PI) / 6,
                  }
                : {
                    ...c,
                    zoom: clamp(c.zoom * (action === 'in' ? 1.25 : 0.8)),
                  },
          )
        }
      />
      <svg
        viewBox="-240 -240 480 480"
        aria-label="3D product clusters"
        className="w-full h-[clamp(360px,58svh,600px)] touch-none cursor-grab active:cursor-grabbing"
        onPointerDown={(e) => {
          drag.current = { x: e.clientX, y: e.clientY }
          e.currentTarget.setPointerCapture(e.pointerId)
        }}
        onLostPointerCapture={() => {
          drag.current = null
        }}
        onPointerMove={(e) => {
          if (!drag.current) return
          const dx = e.clientX - drag.current.x,
            dy = e.clientY - drag.current.y
          drag.current = { x: e.clientX, y: e.clientY }
          set((c) => ({
            ...c,
            yaw: c.yaw + dx * 0.012,
            pitch: c.pitch + dy * 0.012,
          }))
        }}
        onWheel={(e) =>
          set((c) => ({
            ...c,
            zoom: clamp(c.zoom * Math.exp(-e.deltaY * 0.001)),
          }))
        }
      >
        {projected.map(({ x, y, i, depth, category }) =>
          hidden.includes(category) ? null : (
            <circle
              key={i}
              cx={x}
              cy={y}
              r={4 + depth / (215 * zoom)}
              fill={color(category)}
              opacity={0.83}
              onPointerEnter={() => pick(i)}
              onPointerDown={() => pick(i)}
            />
          ),
        )}
      </svg>
      <p className="min-h-12">
        {detail
          ? detail.category +
            ' · $' +
            detail.price.toFixed(2) +
            ' · ' +
            detail.description.slice(0, 150)
          : 'Hover or tap a point to inspect a product.'}
      </p>
      <div className="flex gap-3 flex-wrap">
        {categories.map((c) => (
          <button
            type="button"
            key={c}
            aria-pressed={!hidden.includes(c)}
            className="flex items-center gap-2 aria-[pressed=false]:opacity-40"
            onClick={() =>
              hide((h) =>
                h.includes(c) ? h.filter((a) => a !== c) : [...h, c],
              )
            }
          >
            <span
              className="size-3 rounded-full"
              style={{ background: color(c) }}
            />
            {c}
          </button>
        ))}
      </div>
    </>
  )
}
