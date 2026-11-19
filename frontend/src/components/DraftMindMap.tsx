import {
  FullscreenExitOutlined,
  FullscreenOutlined,
  MinusOutlined,
  PlusOutlined,
  RedoOutlined,
} from '@ant-design/icons'
import { Button, Space } from 'antd'
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { GeneratedCase } from '../routes/aiGenerateChanges'
import { formatStepsText } from '../utils/formatStepsText'

type DraftMindMapProps = {
  cases: GeneratedCase[]
  empty: ReactNode
  onCaseClick: (item: GeneratedCase) => void
}

type TreeKind = 'root' | 'module' | 'case' | 'detail'

type TreeNode = {
  id: string
  title: string
  kind: TreeKind
  caseRef?: GeneratedCase
  children: TreeNode[]
}

const H_GAP = 28
const V_GAP = 6
const NODE_PAD_X = 10
const NODE_PAD_Y = 6
const LINE_H = 16
const TEXT_FONT = '12px system-ui, sans-serif'
const FALLBACK_CHAR_W = 12

let measureCtx: CanvasRenderingContext2D | null = null

function getMeasureCtx(): CanvasRenderingContext2D | null {
  if (measureCtx) return measureCtx
  if (typeof document === 'undefined') return null
  const canvas = document.createElement('canvas')
  measureCtx = canvas.getContext('2d')
  if (measureCtx) measureCtx.font = TEXT_FONT
  return measureCtx
}

function textWidthPx(text: string): number {
  const ctx = getMeasureCtx()
  if (ctx) return ctx.measureText(text).width
  return text.length * FALLBACK_CHAR_W
}

function wrapParagraph(text: string, maxContentPx: number): string[] {
  if (!text) return []
  const lines: string[] = []
  let line = ''
  for (const ch of text) {
    const next = line + ch
    if (textWidthPx(next) > maxContentPx && line.length > 0) {
      lines.push(line)
      line = ch
    } else {
      line = next
    }
  }
  if (line) lines.push(line)
  return lines
}

function layoutNodeTitle(
  title: string,
  maxContentPx: number,
): { lines: string[]; w: number; h: number } {
  const raw = title.trim() ? title : '—'
  const lines: string[] = []
  for (const para of raw.split('\n')) {
    const segment = para.trimEnd()
    if (!segment) continue
    lines.push(...wrapParagraph(segment, maxContentPx))
  }
  if (lines.length === 0) lines.push('—')
  return {
    lines,
    w: maxContentPx + NODE_PAD_X * 2,
    h: lines.length * LINE_H + NODE_PAD_Y * 2,
  }
}

function measureText(title: string, maxContentPx = 220) {
  return layoutNodeTitle(title, maxContentPx)
}

/** 将并列详情节点串成单链：priority → precondition → … */
function linkDetailChain(nodes: TreeNode[]): TreeNode[] {
  if (nodes.length === 0) return []
  const chain = nodes.map((n) => ({ ...n, children: [] as TreeNode[] }))
  for (let i = 0; i < chain.length - 1; i++) {
    chain[i].children = [chain[i + 1]]
  }
  return [chain[0]]
}

function buildTree(cases: GeneratedCase[]): TreeNode {
  const byModule = new Map<string, GeneratedCase[]>()
  for (const c of cases) {
    const key = c.module?.trim() || '未分类'
    const list = byModule.get(key) ?? []
    list.push(c)
    byModule.set(key, list)
  }

  const moduleNodes: TreeNode[] = []
  for (const [moduleName, moduleCases] of byModule) {
    const caseNodes: TreeNode[] = moduleCases.map((c, idx) => {
      const kids: TreeNode[] = []
      const meta = [
        `优先级: ${c.priority?.trim() || '—'}`,
        `类型: ${c.case_type?.trim() || '—'}`,
      ]
      kids.push({
        id: `case-meta-${moduleName}-${idx}`,
        title: meta.join(' · '),
        kind: 'detail',
        children: [],
      })
      const pre = c.precondition?.trim()
      if (pre) {
        kids.push({
          id: `case-pre-${moduleName}-${idx}`,
          title: `前置条件: ${pre}`,
          kind: 'detail',
          children: [],
        })
      }
      const td = c.test_data?.trim()
      if (td) {
        kids.push({
          id: `case-td-${moduleName}-${idx}`,
          title: `测试数据: ${td}`,
          kind: 'detail',
          children: [],
        })
      }
      const stepsText = formatStepsText(c.steps)
      if (stepsText) {
        kids.push({
          id: `case-steps-${moduleName}-${idx}`,
          title: `步骤:\n${stepsText}`,
          kind: 'detail',
          children: [],
        })
      }
      const overall = c.overall_expected?.trim()
      if (overall) {
        kids.push({
          id: `case-overall-${moduleName}-${idx}`,
          title: `总体期望: ${overall}`,
          kind: 'detail',
          children: [],
        })
      }
      return {
        id: `case-${moduleName}-${idx}`,
        title: c.title?.trim() || `用例#${idx + 1}`,
        kind: 'case',
        caseRef: c,
        children: linkDetailChain(kids),
      }
    })
    moduleNodes.push({
      id: `mod-${moduleName}`,
      title: moduleName,
      kind: 'module',
      children: caseNodes,
    })
  }

  return {
    id: 'root',
    title: '用例草稿',
    kind: 'root',
    children: moduleNodes,
  }
}

type LayoutNode = TreeNode & {
  x: number
  y: number
  w: number
  h: number
  lines: string[]
  subtreeH: number
}

function maxTextWidth(kind: TreeKind): number {
  if (kind === 'detail') return 260
  if (kind === 'case') return 200
  return 180
}

function layoutTree(root: TreeNode): { nodes: LayoutNode[]; width: number; height: number } {
  const flat: LayoutNode[] = []
  const maxWByDepth = new Map<number, number>()

  function scanWidths(node: TreeNode, depth: number) {
    const { w } = measureText(node.title, maxTextWidth(node.kind))
    maxWByDepth.set(depth, Math.max(maxWByDepth.get(depth) ?? 0, w))
    node.children.forEach((c) => scanWidths(c, depth + 1))
  }
  scanWidths(root, 0)

  function xAt(depth: number): number {
    let x = 12
    for (let d = 0; d < depth; d++) {
      x += (maxWByDepth.get(d) ?? 0) + H_GAP
    }
    return x
  }

  function subtreeHeight(node: TreeNode): number {
    const { h } = measureText(node.title, maxTextWidth(node.kind))
    if (node.children.length === 0) return h
    const kids =
      node.children.reduce((sum, c) => sum + subtreeHeight(c), 0) +
      V_GAP * Math.max(0, node.children.length - 1)
    return Math.max(h, kids)
  }

  function place(node: TreeNode, depth: number, yTop: number) {
    const { lines, w, h } = measureText(node.title, maxTextWidth(node.kind))
    const subH = subtreeHeight(node)
    const y = yTop + (subH - h) / 2
    const ln: LayoutNode = {
      ...node,
      x: xAt(depth),
      y,
      w,
      h,
      lines,
      subtreeH: subH,
    }
    flat.push(ln)

    let cy = yTop
    for (const child of node.children) {
      const ch = subtreeHeight(child)
      place(child, depth + 1, cy)
      cy += ch + V_GAP
    }
  }

  place(root, 0, 12)

  let maxX = 0
  let maxY = 0
  for (const n of flat) {
    maxX = Math.max(maxX, n.x + n.w)
    maxY = Math.max(maxY, n.y + n.h)
  }
  return { nodes: flat, width: maxX + 24, height: maxY + 24 }
}

function nodeClass(kind: TreeKind): string {
  if (kind === 'root') return 'draft-mindmap-node is-root'
  if (kind === 'module') return 'draft-mindmap-node is-module'
  if (kind === 'case') return 'draft-mindmap-node is-case'
  return 'draft-mindmap-node is-detail'
}

export default function DraftMindMap({ cases, empty, onCaseClick }: DraftMindMapProps) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const viewportRef = useRef<HTMLDivElement>(null)
  const [pan, setPan] = useState({ x: 24, y: 24 })
  const [scale, setScale] = useState(1)
  const [isFullscreen, setIsFullscreen] = useState(false)
  const dragRef = useRef<{ px: number; py: number; ox: number; oy: number } | null>(null)

  const tree = useMemo(() => buildTree(cases), [cases])
  const layout = useMemo(() => layoutTree(tree), [tree])

  useLayoutEffect(() => {
    setPan({ x: 24, y: 24 })
    setScale(1)
  }, [cases.length])

  useEffect(() => {
    const sync = () => {
      const el = wrapRef.current
      setIsFullscreen(Boolean(el && document.fullscreenElement === el))
    }
    document.addEventListener('fullscreenchange', sync)
    return () => document.removeEventListener('fullscreenchange', sync)
  }, [])

  const toggleFullscreen = useCallback(async () => {
    const el = wrapRef.current
    if (!el) return
    try {
      if (document.fullscreenElement === el) {
        await document.exitFullscreen()
      } else {
        await el.requestFullscreen()
      }
    } catch {
      /* ignore — user agent may block */
    }
  }, [])

  const onPointerDown = useCallback(
    (e: React.PointerEvent) => {
      if (e.button !== 0) return
      const t = e.target as HTMLElement
      if (t.closest('.draft-mindmap-node.is-case')) return
      dragRef.current = { px: e.clientX, py: e.clientY, ox: pan.x, oy: pan.y }
      viewportRef.current?.setPointerCapture(e.pointerId)
    },
    [pan.x, pan.y],
  )

  const onPointerMove = useCallback((e: React.PointerEvent) => {
    const d = dragRef.current
    if (!d) return
    setPan({ x: d.ox + (e.clientX - d.px), y: d.oy + (e.clientY - d.py) })
  }, [])

  const onPointerUp = useCallback((e: React.PointerEvent) => {
    dragRef.current = null
    try {
      viewportRef.current?.releasePointerCapture(e.pointerId)
    } catch {
      /* ignore */
    }
  }, [])

  const onWheel = useCallback((e: React.WheelEvent) => {
    e.preventDefault()
    const delta = e.deltaY > 0 ? -0.08 : 0.08
    setScale((s) => Math.min(2.5, Math.max(0.35, s + delta)))
  }, [])

  const edges = useMemo(() => {
    const byId = new Map(layout.nodes.map((n) => [n.id, n]))
    const lines: { x1: number; y1: number; x2: number; y2: number; key: string }[] = []
    for (const parent of layout.nodes) {
      for (const child of parent.children) {
        const cn = byId.get(child.id)
        if (!cn) continue
        lines.push({
          x1: parent.x + parent.w,
          y1: parent.y + parent.h / 2,
          x2: cn.x,
          y2: cn.y + cn.h / 2,
          key: `${parent.id}-${child.id}`,
        })
      }
    }
    return lines
  }, [layout.nodes])

  if (cases.length === 0) {
    return <div className="draft-mindmap-wrap is-empty">{empty}</div>
  }

  function edgePath(x1: number, y1: number, x2: number, y2: number) {
    const mid = (x1 + x2) / 2
    return `M ${x1} ${y1} L ${mid} ${y1} L ${mid} ${y2} L ${x2} ${y2}`
  }

  return (
    <div
      ref={wrapRef}
      className={`draft-mindmap-wrap${isFullscreen ? ' is-fullscreen' : ''}`}
    >
      <div className="draft-mindmap-toolbar">
        <Space size={4}>
          <Button
            size="small"
            icon={isFullscreen ? <FullscreenExitOutlined /> : <FullscreenOutlined />}
            aria-label={isFullscreen ? '退出全屏' : '全屏'}
            onClick={() => void toggleFullscreen()}
          />
          <Button
            size="small"
            icon={<MinusOutlined />}
            aria-label="缩小"
            onClick={() => setScale((s) => Math.max(0.35, s - 0.1))}
          />
          <Button
            size="small"
            icon={<PlusOutlined />}
            aria-label="放大"
            onClick={() => setScale((s) => Math.min(2.5, s + 0.1))}
          />
          <Button
            size="small"
            icon={<RedoOutlined />}
            aria-label="重置视图"
            onClick={() => {
              setScale(1)
              setPan({ x: 24, y: 24 })
            }}
          />
          <span className="draft-mindmap-scale-hint">{Math.round(scale * 100)}%</span>
        </Space>
      </div>
      <div
        ref={viewportRef}
        className="draft-mindmap-viewport"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onWheel={onWheel}
      >
        <svg
          className="draft-mindmap-canvas"
          width={layout.width}
          height={layout.height}
          style={{
            transform: `translate(${pan.x}px, ${pan.y}px) scale(${scale})`,
            transformOrigin: '0 0',
          }}
        >
          <g className="draft-mindmap-edges">
            {edges.map((e) => (
              <path
                key={e.key}
                d={edgePath(e.x1, e.y1, e.x2, e.y2)}
                className="draft-mindmap-edge"
                fill="none"
              />
            ))}
          </g>
          <g className="draft-mindmap-nodes">
            {layout.nodes.map((n) => (
              <g
                key={n.id}
                className={nodeClass(n.kind)}
                transform={`translate(${n.x}, ${n.y})`}
                role={n.kind === 'case' ? 'button' : undefined}
                tabIndex={n.kind === 'case' ? 0 : undefined}
                onClick={
                  n.kind === 'case' && n.caseRef
                    ? (ev) => {
                        ev.stopPropagation()
                        onCaseClick(n.caseRef!)
                      }
                    : undefined
                }
                onKeyDown={
                  n.kind === 'case' && n.caseRef
                    ? (ev) => {
                        if (ev.key === 'Enter' || ev.key === ' ') {
                          ev.preventDefault()
                          onCaseClick(n.caseRef!)
                        }
                      }
                    : undefined
                }
              >
                <rect
                  className="draft-mindmap-node-bg"
                  width={n.w}
                  height={n.h}
                  rx={6}
                  ry={6}
                />
                <text className="draft-mindmap-node-text" x={NODE_PAD_X} y={NODE_PAD_Y + 12}>
                  {n.lines.map((line, i) => (
                    <tspan key={i} x={NODE_PAD_X} dy={i === 0 ? 0 : LINE_H}>
                      {line}
                    </tspan>
                  ))}
                </text>
              </g>
            ))}
          </g>
        </svg>
      </div>
    </div>
  )
}