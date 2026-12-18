import { useMemo, useState } from 'react'
import type { ConstellationNode, ConstellationOut } from '../types/echodesk'

interface MemoryConstellationProps {
  constellation: ConstellationOut | null
  highlightedMemoryIds: string[]
  dissolving: boolean
  hiddenOnMobile?: boolean
  onSelectMemoryNode?: (node: ConstellationNode) => void
}

const CATEGORY_COLORS: Record<ConstellationNode['category'], string> = {
  anchor: '#f59e0b',
  profile: '#e7dfd3',
  preference: '#fbbf24',
  issue: '#d97706',
  fix_worked: '#6ee7b7',
  fix_failed: '#fb7185',
}

interface PositionedNode {
  node: ConstellationNode
  x: number
  y: number
}

export function MemoryConstellation({
  constellation,
  highlightedMemoryIds,
  dissolving,
  hiddenOnMobile = false,
  onSelectMemoryNode,
}: MemoryConstellationProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null)

  const positioned = useMemo<PositionedNode[]>(() => {
    const nodes = constellation?.nodes ?? []
    if (nodes.length === 0) return []

    const cx = 180
    const cy = 180
    const out: PositionedNode[] = []
    const satellites = nodes.filter((n) => n.id !== 'anchor-customer')
    const anchor = nodes.find((n) => n.id === 'anchor-customer')

    if (anchor) {
      out.push({ node: anchor, x: cx, y: cy })
    }

    satellites.forEach((node, idx) => {
      const total = satellites.length
      const angle = (idx / Math.max(1, total)) * Math.PI * 2 - Math.PI / 2
      const ringRadius = idx % 2 === 0 ? 102 : 134
      out.push({
        node,
        x: cx + Math.cos(angle) * ringRadius,
        y: cy + Math.sin(angle) * ringRadius,
      })
    })
    return out
  }, [constellation])

  const posMap = useMemo(() => {
    const m = new Map<string, PositionedNode>()
    for (const item of positioned) m.set(item.node.id, item)
    return m
  }, [positioned])

  const selectedNode =
    positioned.find((p) => p.node.id === selectedId)?.node ??
    positioned.find((p) => highlightedMemoryIds.includes(p.node.id))?.node ??
    null

  const highlightSet = useMemo(() => new Set(highlightedMemoryIds), [highlightedMemoryIds])

  return (
    <aside
      className={`zone-pane ${hiddenOnMobile ? 'mobile-hidden' : ''}`}
      aria-label="Memory Constellation"
    >
      <div className="zone-header">
        <div>
          <h2 className="zone-title">Memory Constellation</h2>
          <div className="zone-subtitle">
            {constellation
              ? `${Math.max(0, constellation.nodes.length - 1)} memories · ${constellation.source}`
              : 'Loading graph…'}
          </div>
        </div>
        {highlightedMemoryIds.length > 0 && (
          <span className="status-chip" style={{ borderColor: 'var(--amber-border)', color: 'var(--amber-300)' }}>
            {highlightedMemoryIds.length} active
          </span>
        )}
      </div>

      <div className="zone-body">
        <div className="constellation-stage">
          <svg
            viewBox="0 0 360 360"
            width="100%"
            height="100%"
            role="img"
            aria-label="Interactive graph of customer memories"
            className={dissolving ? 'constellation-dissolving' : ''}
          >
            {/* Ambient orbital guides */}
            <circle cx="180" cy="180" r="102" fill="none" stroke="rgba(242,237,228,0.05)" strokeDasharray="3 5" />
            <circle cx="180" cy="180" r="134" fill="none" stroke="rgba(242,237,228,0.04)" strokeDasharray="2 6" />

            {/* Edges */}
            {constellation?.edges.map((edge, idx) => {
              const src = posMap.get(edge.source)
              const dst = posMap.get(edge.target)
              if (!src || !dst) return null
              const isLit = highlightSet.has(edge.target) || highlightSet.has(edge.source)
              return (
                <line
                  key={`${edge.source}-${edge.target}-${idx}`}
                  x1={src.x}
                  y1={src.y}
                  x2={dst.x}
                  y2={dst.y}
                  stroke={
                    isLit
                      ? 'rgba(245, 158, 11, 0.65)'
                      : edge.relation === 'shared_entity'
                        ? 'rgba(242, 237, 228, 0.14)'
                        : 'rgba(242, 237, 228, 0.08)'
                  }
                  strokeWidth={isLit ? 1.6 : 1}
                  strokeDasharray={edge.relation === 'shared_entity' ? '3 3' : undefined}
                />
              )
            })}

            {/* Nodes */}
            {positioned.map(({ node, x, y }) => {
              const isAnchor = node.category === 'anchor'
              const isLit = highlightSet.has(node.id)
              const isSelected = selectedNode?.id === node.id
              const fill = CATEGORY_COLORS[node.category]
              const radius = isAnchor ? 15 : isLit || isSelected ? 10 : 7.5

              return (
                <g
                  key={node.id}
                  transform={`translate(${x}, ${y})`}
                  style={{ cursor: 'pointer' }}
                  onClick={() => {
                    setSelectedId(node.id)
                    onSelectMemoryNode?.(node)
                  }}
                >
                  {(isLit || isAnchor) && (
                    <circle
                      cx={0}
                      cy={0}
                      r={radius + 6}
                      fill="none"
                      stroke="#f59e0b"
                      className={isLit ? 'node-ripple' : undefined}
                      opacity={isAnchor ? 0.35 : 0.8}
                    />
                  )}
                  <circle
                    cx={0}
                    cy={0}
                    r={radius}
                    fill={isAnchor ? '#141820' : fill}
                    stroke={isLit || isSelected ? '#fbbf24' : fill}
                    strokeWidth={isAnchor ? 2.2 : isSelected ? 2 : 1}
                    fillOpacity={isAnchor ? 1 : 0.88}
                  />
                  {isAnchor ? (
                    <text
                      y={29}
                      textAnchor="middle"
                      fill="#f2ede4"
                      fontSize="11"
                      fontFamily="Instrument Serif, Georgia, serif"
                    >
                      {node.label}
                    </text>
                  ) : (
                    <text
                      y={radius + 12}
                      textAnchor="middle"
                      fill={isLit || isSelected ? '#fcd34d' : '#b2a999'}
                      fontSize="8.8"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {node.label.length > 18 ? `${node.label.slice(0, 17)}…` : node.label}
                    </text>
                  )}
                </g>
              )
            })}
          </svg>
        </div>

        <div className="constellation-legend" aria-label="Node categories">
          <span className="legend-item">
            <span className="legend-dot" style={{ background: CATEGORY_COLORS.issue }} />
            Issue
          </span>
          <span className="legend-item">
            <span className="legend-dot" style={{ background: CATEGORY_COLORS.preference }} />
            Preference
          </span>
          <span className="legend-item">
            <span className="legend-dot" style={{ background: CATEGORY_COLORS.fix_worked }} />
            Fix Worked
          </span>
          <span className="legend-item">
            <span className="legend-dot" style={{ background: CATEGORY_COLORS.fix_failed }} />
            Fix Failed
          </span>
        </div>

        <div className="briefing-card" style={{ marginTop: 14 }}>
          <div className="card-kicker">
            <span>{selectedNode ? `Node · ${selectedNode.category}` : 'Inspect Memory Node'}</span>
            {selectedNode?.confidence_pct !== null && selectedNode?.confidence_pct !== undefined && (
              <span>{selectedNode.confidence_pct}% conf</span>
            )}
          </div>
          {selectedNode ? (
            <>
              <p className="msg-text" style={{ fontSize: 13 }}>
                {selectedNode.full_text}
              </p>
              {selectedNode.date && (
                <div className="zone-subtitle" style={{ marginTop: 6 }}>
                  Recorded: {new Date(selectedNode.date).toLocaleDateString()}
                </div>
              )}
            </>
          ) : (
            <p className="zone-subtitle" style={{ margin: 0 }}>
              Click any node in the Constellation — or click an amber Memory X-Ray phrase in the chat — to inspect its original memory and echo ripple.
            </p>
          )}
        </div>
      </div>
    </aside>
  )
}
