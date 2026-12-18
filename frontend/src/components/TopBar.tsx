import type { CustomerSummary, HealthResponse } from '../types/echodesk'

interface TopBarProps {
  customers: CustomerSummary[]
  activeCustomerId: string
  onSelectCustomer: (id: string) => void
  health: HealthResponse | null
  onOpenShortcuts: () => void
}

export function TopBar({
  customers,
  activeCustomerId,
  onSelectCustomer,
  health,
  onOpenShortcuts,
}: TopBarProps) {
  return (
    <header className="echo-topbar">
      <div className="echo-brand">
        <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
          <circle cx="14" cy="14" r="12" stroke="rgba(245, 158, 11, 0.25)" strokeWidth="1" />
          <circle cx="14" cy="14" r="7.5" stroke="rgba(245, 158, 11, 0.55)" strokeWidth="1.2" />
          <circle cx="14" cy="14" r="3" fill="#f59e0b" />
        </svg>
        <div>
          <div className="echo-brand-title">EchoDesk</div>
          <div className="echo-brand-sub">Hindsight Support Memory</div>
        </div>
      </div>

      <nav className="customer-tabs" aria-label="Demo customers">
        {customers.map((c, idx) => {
          const isActive = c.id === activeCustomerId
          const isAtRisk = c.latest_frustration_score >= 70
          return (
            <button
              key={c.id}
              type="button"
              className={`customer-pill ${isActive ? 'active' : ''}`}
              onClick={() => onSelectCustomer(c.id)}
              title={`${c.name} · ${c.company} (Shortcut: ${idx + 1})`}
            >
              <span className="pill-avatar">{c.avatar_initials}</span>
              <span className="pill-name">{c.name}</span>
              <span className="pill-meta">{c.plan}</span>
              {isAtRisk && <span className="risk-dot" title="Churn risk: high frustration" />}
              {c.pending_contradictions > 0 && (
                <span className="contradiction-dot" title="Pending memory contradiction" />
              )}
              <kbd className="kbd-hint">{idx + 1}</kbd>
            </button>
          )
        })}
      </nav>

      <div className="topbar-status">
        <span className="status-chip" title={health?.hindsight_url ?? 'Hindsight endpoint'}>
          <span className={`status-led ${health?.hindsight_connected ? 'online' : ''}`} />
          {health?.hindsight_connected ? 'Hindsight Live' : 'Hindsight Fallback'}
        </span>
        <span className="status-chip">
          <span className={`status-led ${health?.groq_configured ? 'good' : ''}`} />
          {health?.groq_configured ? 'Groq Ready' : 'Groq Key Needed'}
        </span>
        <button
          type="button"
          className="btn-ghost"
          onClick={onOpenShortcuts}
          aria-label="Keyboard shortcuts"
          title="Keyboard shortcuts (?)"
        >
          <kbd className="kbd-hint">?</kbd>
        </button>
      </div>
    </header>
  )
}
