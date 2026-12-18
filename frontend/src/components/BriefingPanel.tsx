import { useState } from 'react'
import type { BriefingBundleOut } from '../types/echodesk'

interface BriefingPanelProps {
  briefing: BriefingBundleOut | null
  memoryWipedAt: string | null
  hiddenOnMobile?: boolean
  onForgetMe: () => Promise<void>
}

function FrustrationSparkline({ scores }: { scores: number[] }) {
  if (scores.length === 0) return null
  const width = 260
  const height = 64
  const pad = 8
  const stepX = scores.length > 1 ? (width - pad * 2) / (scores.length - 1) : 0

  const points = scores.map((val, i) => {
    const x = scores.length === 1 ? width / 2 : pad + i * stepX
    const y = height - pad - (Math.min(100, Math.max(0, val)) / 100) * (height - pad * 2)
    return { x, y, val }
  })

  const poly = points.map((p) => `${p.x},${p.y}`).join(' ')
  const latest = scores[scores.length - 1]
  const strokeColor = latest >= 70 ? '#fb7185' : latest >= 45 ? '#f59e0b' : '#6ee7b7'

  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" height={height} role="img" aria-label="Frustration trend sparkline">
      <line x1={pad} y1={height - pad - 0.7 * (height - pad * 2)} x2={width - pad} y2={height - pad - 0.7 * (height - pad * 2)} stroke="rgba(251,113,133,0.22)" strokeDasharray="3 4" />
      {points.length > 1 && (
        <polyline fill="none" stroke={strokeColor} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" points={poly} />
      )}
      {points.map((p, idx) => (
        <circle
          key={idx}
          cx={p.x}
          cy={p.y}
          r={idx === points.length - 1 ? 4 : 2.6}
          fill={idx === points.length - 1 ? strokeColor : '#f2ede4'}
        />
      ))}
    </svg>
  )
}

export function BriefingPanel({
  briefing,
  memoryWipedAt,
  hiddenOnMobile = false,
  onForgetMe,
}: BriefingPanelProps) {
  const [confirmForget, setConfirmForget] = useState(false)
  const [wiping, setWiping] = useState(false)

  async function handleConfirmForget() {
    setWiping(true)
    try {
      await onForgetMe()
      setConfirmForget(false)
    } finally {
      setWiping(false)
    }
  }

  return (
    <aside
      className={`zone-pane ${hiddenOnMobile ? 'mobile-hidden' : ''}`}
      aria-label="Agent Briefing"
    >
      <div className="zone-header">
        <div>
          <h2 className="zone-title">Agent Briefing</h2>
          <div className="zone-subtitle">
            {briefing ? `Hindsight ${briefing.briefing.source}` : 'Synthesizing…'}
          </div>
        </div>
      </div>

      <div className="zone-body">
        {briefing && (
          <>
            {/* 4. Pre-Call Briefing */}
            <div className="briefing-card">
              <div className="card-kicker">
                <span>10-Second Pre-Call Briefing</span>
                <span>reflect</span>
              </div>
              <p className="msg-text" style={{ fontSize: 13 }}>
                {briefing.briefing.who_they_are}
              </p>

              {briefing.briefing.recurring_issues.length > 0 && (
                <>
                  <div className="zone-subtitle" style={{ marginTop: 10, color: 'var(--paper-200)' }}>
                    Recurring Issues
                  </div>
                  <ul className="briefing-list">
                    {briefing.briefing.recurring_issues.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ul>
                </>
              )}

              {briefing.briefing.what_works.length > 0 && (
                <>
                  <div className="zone-subtitle" style={{ marginTop: 10, color: 'var(--sage-400)' }}>
                    What Works
                  </div>
                  <ul className="briefing-list">
                    {briefing.briefing.what_works.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ul>
                </>
              )}

              {briefing.briefing.what_to_avoid.length > 0 && (
                <>
                  <div className="zone-subtitle" style={{ marginTop: 10, color: 'var(--coral-400)' }}>
                    What To Avoid
                  </div>
                  <ul className="briefing-list">
                    {briefing.briefing.what_to_avoid.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ul>
                </>
              )}
            </div>

            {/* 6. Frustration Radar */}
            <div
              className="briefing-card"
              style={
                briefing.frustration_radar.at_risk
                  ? { borderColor: 'var(--coral-border)', background: 'rgba(251, 113, 133, 0.05)' }
                  : undefined
              }
            >
              <div className="card-kicker">
                <span>Frustration Radar</span>
                <span
                  style={{
                    color: briefing.frustration_radar.at_risk ? 'var(--coral-400)' : 'var(--paper-200)',
                  }}
                >
                  {briefing.frustration_radar.current_score}/100 ·{' '}
                  {briefing.frustration_radar.trend_delta >= 0 ? '+' : ''}
                  {briefing.frustration_radar.trend_delta}
                </span>
              </div>

              <FrustrationSparkline
                scores={briefing.frustration_radar.history.map((h) => h.score)}
              />

              {briefing.frustration_radar.at_risk ? (
                <div className="zone-subtitle" style={{ color: 'var(--coral-400)', marginTop: 6 }}>
                  CHURN RISK: Escalating frustration across {briefing.frustration_radar.history.length} visits
                </div>
              ) : (
                <div className="zone-subtitle" style={{ marginTop: 4 }}>
                  Sentiment: {briefing.frustration_radar.sentiment_label} across{' '}
                  {briefing.frustration_radar.history.length} visits
                </div>
              )}
            </div>

            {/* 3. Fix Confidence Meter */}
            <div className="briefing-card">
              <div className="card-kicker">
                <span>Fix Confidence Meter</span>
                <span>21d decay</span>
              </div>
              {briefing.fix_confidence.length === 0 ? (
                <div className="zone-subtitle">No solution outcomes recorded yet.</div>
              ) : (
                briefing.fix_confidence.map((item) => (
                  <div key={item.solution_key} className="confidence-row">
                    <div className="confidence-top">
                      <span>{item.solution_label}</span>
                      <span className="confidence-pct">{item.confidence_pct}%</span>
                    </div>
                    <div className="meter-track">
                      <div
                        className={`meter-fill ${item.recommendation}`}
                        style={{ width: `${item.confidence_pct}%` }}
                      />
                    </div>
                    <div className="zone-subtitle">
                      {item.worked_count} worked · {item.failed_count} failed · {item.recommendation}
                    </div>
                  </div>
                ))
              )}
            </div>

            {/* 7. Forget Me */}
            <div className="briefing-card" style={{ borderColor: 'rgba(251, 113, 133, 0.24)' }}>
              <div className="card-kicker">
                <span>Privacy &amp; Memory Control</span>
                <span>adelete_bank</span>
              </div>
              {memoryWipedAt && (
                <div className="zone-subtitle" style={{ marginBottom: 8, color: 'var(--amber-300)' }}>
                  Bank wiped at {new Date(memoryWipedAt).toLocaleString()}
                </div>
              )}
              {!confirmForget ? (
                <button
                  type="button"
                  className="btn-ghost failed"
                  onClick={() => setConfirmForget(true)}
                >
                  Forget Me (Delete Memories)
                </button>
              ) : (
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                  <button
                    type="button"
                    className="btn-ghost failed selected"
                    disabled={wiping}
                    onClick={() => void handleConfirmForget()}
                  >
                    {wiping ? 'Wiping Bank…' : 'Confirm Delete Bank'}
                  </button>
                  <button
                    type="button"
                    className="btn-ghost"
                    disabled={wiping}
                    onClick={() => setConfirmForget(false)}
                  >
                    Cancel
                  </button>
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </aside>
  )
}
