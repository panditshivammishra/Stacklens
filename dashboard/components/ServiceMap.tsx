'use client'

import { useEffect, useRef, useState } from 'react'
import type { ServiceMapData } from '../lib/api'
import { serviceColor } from '../lib/format'

interface Node {
  id: string; label: string
  x: number; y: number; vx: number; vy: number
  w: number; h: number
}
interface Edge { from: string; to: string; callCount: number; avgMs: number }

const HEIGHT = 440

export function ServiceMap({ nodes: rawNodes, edges: rawEdges }: ServiceMapData) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [width, setWidth] = useState(0)
  const hasNodes = rawNodes.length > 0

  useEffect(() => {
    const el = wrapRef.current
    if (!el) return
    const ro = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [hasNodes])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas || width === 0) return
    const ctx = canvas.getContext('2d')!

    const dpr = window.devicePixelRatio || 1
    const W = width, H = HEIGHT
    canvas.width = W * dpr
    canvas.height = H * dpr
    canvas.style.width = `${W}px`
    canvas.style.height = `${H}px`
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)

    const css = getComputedStyle(document.documentElement)
    const token = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback
    const C = {
      ink: token('--ink', '#ebe9e3'),
      muted: token('--ink-muted', '#a3a097'),
      faint: token('--ink-faint', '#6c6960'),
      line: token('--line-strong', '#34332e'),
      panel: token('--panel', '#121211'),
      canvas: token('--canvas', '#0b0b0a'),
    }
    const mono = token('--font-plex-mono', 'ui-monospace, monospace')
    const LABEL_FONT = `12px ${mono}`
    const EDGE_FONT = `10.5px ${mono}`

    ctx.font = LABEL_FONT
    const nodes: Node[] = rawNodes.map((n, i) => {
      const angle = (2 * Math.PI * i) / rawNodes.length
      const r = Math.min(W, H) * 0.3
      return {
        id: n.id,
        label: n.name,
        x: W / 2 + r * Math.cos(angle),
        y: H / 2 + r * Math.sin(angle),
        vx: 0, vy: 0,
        w: ctx.measureText(n.name).width + 30,
        h: 26,
      }
    })

    const edges: Edge[] = rawEdges.map(e => ({
      from: e.from_service_id,
      to: e.to_service_id,
      callCount: e.call_count,
      avgMs: e.avg_duration_ms,
    }))

    const nodeById = new Map(nodes.map(n => [n.id, n]))
    let running = true
    let frame = 0

    const simulate = (): number => {
      const REPULSION = 9000
      const SPRING = 0.012
      const DAMPING = 0.82
      const REST_LEN = Math.max(200, W * 0.2)
      const GRAVITY = 0.004

      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const a = nodes[i], b = nodes[j]
          const dx = b.x - a.x, dy = b.y - a.y
          const dist = Math.sqrt(dx * dx + dy * dy) || 1
          const force = REPULSION / (dist * dist)
          a.vx -= (dx / dist) * force
          a.vy -= (dy / dist) * force
          b.vx += (dx / dist) * force
          b.vy += (dy / dist) * force
        }
      }

      for (const e of edges) {
        const a = nodeById.get(e.from), b = nodeById.get(e.to)
        if (!a || !b) continue
        const dx = b.x - a.x, dy = b.y - a.y
        const dist = Math.sqrt(dx * dx + dy * dy) || 1
        const force = (dist - REST_LEN) * SPRING
        a.vx += (dx / dist) * force
        a.vy += (dy / dist) * force
        b.vx -= (dx / dist) * force
        b.vy -= (dy / dist) * force
      }

      let energy = 0
      for (const n of nodes) {
        n.vx += (W / 2 - n.x) * GRAVITY
        n.vy += (H / 2 - n.y) * GRAVITY
        n.vx *= DAMPING; n.vy *= DAMPING
        n.x = Math.max(n.w / 2 + 8, Math.min(W - n.w / 2 - 8, n.x + n.vx))
        n.y = Math.max(n.h / 2 + 8, Math.min(H - n.h / 2 - 8, n.y + n.vy))
        energy += n.vx * n.vx + n.vy * n.vy
      }
      return energy
    }

    const boundary = (a: Node, b: Node, gap = 5) => {
      const dx = b.x - a.x, dy = b.y - a.y
      const tx = dx === 0 ? Infinity : (b.w / 2 + gap) / Math.abs(dx)
      const ty = dy === 0 ? Infinity : (b.h / 2 + gap) / Math.abs(dy)
      const t = Math.min(tx, ty)
      return { x: b.x - dx * t, y: b.y - dy * t }
    }

    const draw = () => {
      ctx.clearRect(0, 0, W, H)

      for (const e of edges) {
        const a = nodeById.get(e.from), b = nodeById.get(e.to)
        if (!a || !b) continue
        const start = boundary(b, a, 3)
        const end = boundary(a, b)

        ctx.beginPath()
        ctx.moveTo(start.x, start.y)
        ctx.lineTo(end.x, end.y)
        ctx.strokeStyle = C.faint
        ctx.lineWidth = Math.min(4, 1 + Math.log10(e.callCount + 1) * 0.8)
        ctx.stroke()

        const angle = Math.atan2(end.y - start.y, end.x - start.x)
        ctx.beginPath()
        ctx.moveTo(end.x, end.y)
        ctx.lineTo(end.x - 8 * Math.cos(angle - 0.42), end.y - 8 * Math.sin(angle - 0.42))
        ctx.lineTo(end.x - 8 * Math.cos(angle + 0.42), end.y - 8 * Math.sin(angle + 0.42))
        ctx.closePath()
        ctx.fillStyle = C.muted
        ctx.fill()

        const text = `${e.callCount.toLocaleString('en-US')} calls · ${Math.round(e.avgMs)} ms`
        ctx.font = EDGE_FONT
        const tw = ctx.measureText(text).width
        const mx = (start.x + end.x) / 2, my = (start.y + end.y) / 2
        ctx.fillStyle = C.canvas
        ctx.fillRect(mx - tw / 2 - 5, my - 8, tw + 10, 16)
        ctx.fillStyle = C.faint
        ctx.textAlign = 'center'
        ctx.textBaseline = 'middle'
        ctx.fillText(text, mx, my)
      }

      ctx.font = LABEL_FONT
      for (const n of nodes) {
        const x = n.x - n.w / 2, y = n.y - n.h / 2
        ctx.beginPath()
        ctx.roundRect(x, y, n.w, n.h, 4)
        ctx.fillStyle = C.panel
        ctx.fill()
        ctx.lineWidth = 1
        ctx.strokeStyle = C.line
        ctx.stroke()

        ctx.fillStyle = serviceColor(n.label)
        ctx.beginPath()
        ctx.roundRect(x + 10, n.y - 4, 8, 8, 2)
        ctx.fill()

        ctx.fillStyle = C.ink
        ctx.textAlign = 'left'
        ctx.textBaseline = 'middle'
        ctx.fillText(n.label, x + 24, n.y + 0.5)
      }
    }

    const tick = () => {
      if (!running) return
      const energy = simulate()
      draw()
      frame++
      if ((frame > 60 && energy < 0.02) || frame > 900) return
      requestAnimationFrame(tick)
    }

    requestAnimationFrame(tick)
    return () => { running = false }
  }, [rawNodes, rawEdges, width])

  if (!hasNodes) {
    return (
      <div className="rounded border border-line bg-panel px-5 py-8">
        <p className="text-[13px] text-ink-muted">No services yet.</p>
        <p className="mt-1 text-[13px] text-ink-faint">
          Services appear here once they are created and start sending spans.
        </p>
      </div>
    )
  }

  return (
    <div ref={wrapRef} className="overflow-hidden rounded border border-line bg-canvas">
      <canvas ref={canvasRef} role="img" aria-label="Service dependency map" className="block" />
    </div>
  )
}
