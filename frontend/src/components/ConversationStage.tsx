import { Fragment, useEffect, useRef, useState } from 'react'
import type {
  ContradictionOut,
  CustomerDetail,
  MessageOut,
  TimeTravelResponse,
  XRaySpan,
} from '../types/echodesk'

interface ConversationStageProps {
  customer: CustomerDetail | null
  contradictions: ContradictionOut[]
  xrayEnabled: boolean
  activeTimeTravelMsgId: string | null
  timeTravelMap: Record<string, TimeTravelResponse>
  sending: boolean
  errorMsg: string | null
  hiddenOnMobile?: boolean
  onToggleXray: () => void
  onHighlightMemory: (memoryIds: string[]) => void
  onToggleTimeTravel: (messageId: string) => Promise<void>
  onResolveContradiction: (contradictionId: string, choice: 'use_new' | 'keep_existing') => Promise<void>
  onSendMessage: (message: string) => Promise<void>
  onSubmitFeedback: (messageId: string, outcome: 'worked' | 'failed') => Promise<void>
}

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleDateString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return iso
  }
}

function renderXRayText(
  content: string,
  spans: XRaySpan[],
  xrayEnabled: boolean,
  selectedSpan: XRaySpan | null,
  onSelectSpan: (span: XRaySpan) => void,
) {
  if (!xrayEnabled || spans.length === 0) {
    return content
  }

  // Locate earliest non-overlapping span occurrences inside content
  const matches: Array<{ start: number; end: number; span: XRaySpan }> = []
  for (const span of spans) {
    if (!span.phrase) continue
    const idx = content.indexOf(span.phrase)
    if (idx === -1) continue
    const end = idx + span.phrase.length
    const overlaps = matches.some((m) => !(end <= m.start || idx >= m.end))
    if (!overlaps) {
      matches.push({ start: idx, end, span })
    }
  }

  if (matches.length === 0) return content
  matches.sort((a, b) => a.start - b.start)

  const parts: Array<string | { key: string; span: XRaySpan }> = []
  let cursor = 0
  for (const m of matches) {
    if (m.start > cursor) parts.push(content.slice(cursor, m.start))
    parts.push({ key: `${m.start}-${m.span.memory_id}`, span: m.span })
    cursor = m.end
  }
  if (cursor < content.length) parts.push(content.slice(cursor))

  return parts.map((part, idx) => {
    if (typeof part === 'string') {
      return <Fragment key={idx}>{part}</Fragment>
    }
    const isSelected =
      selectedSpan?.phrase === part.span.phrase && selectedSpan?.memory_id === part.span.memory_id
    return (
      <button
        key={part.key}
        type="button"
        className="xray-chip"
        style={
          isSelected
            ? { background: 'rgba(245, 158, 11, 0.34)', borderBottomWidth: 2 }
            : undefined
        }
        onClick={() => onSelectSpan(part.span)}
        title="Click to inspect original Hindsight memory"
      >
        {part.span.phrase}
      </button>
    )
  })
}

export function ConversationStage({
  customer,
  contradictions,
  xrayEnabled,
  activeTimeTravelMsgId,
  timeTravelMap,
  sending,
  errorMsg,
  hiddenOnMobile = false,
  onToggleXray,
  onHighlightMemory,
  onToggleTimeTravel,
  onResolveContradiction,
  onSendMessage,
  onSubmitFeedback,
}: ConversationStageProps) {
  const [draft, setDraft] = useState('')
  const [feedbackBusyId, setFeedbackBusyId] = useState<string | null>(null)
  const [ttBusyId, setTtBusyId] = useState<string | null>(null)
  const [resolvingId, setResolvingId] = useState<string | null>(null)
  const [selectedSpanByMsg, setSelectedSpanByMsg] = useState<Record<string, XRaySpan | null>>({})
  const scrollRef = useRef<HTMLDivElement | null>(null)

  const activeTicket = customer?.tickets?.[0] ?? null
  const messages: MessageOut[] = activeTicket?.messages ?? []
  const pendingContradictions = contradictions.filter((c) => c.status === 'pending')

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [customer?.id, messages.length])

  async function handleSubmit() {
    const trimmed = draft.trim()
    if (!trimmed || sending) return
    setDraft('')
    await onSendMessage(trimmed)
  }

  async function handleFeedback(msgId: string, outcome: 'worked' | 'failed') {
    setFeedbackBusyId(msgId)
    try {
      await onSubmitFeedback(msgId, outcome)
    } finally {
      setFeedbackBusyId(null)
    }
  }

  async function handleTimeTravel(msgId: string) {
    setTtBusyId(msgId)
    try {
      await onToggleTimeTravel(msgId)
    } finally {
      setTtBusyId(null)
    }
  }

  async function handleResolve(ctrId: string, choice: 'use_new' | 'keep_existing') {
    setResolvingId(ctrId)
    try {
      await onResolveContradiction(ctrId, choice)
    } finally {
      setResolvingId(null)
    }
  }

  return (
    <section
      className={`zone-pane zone-center ${hiddenOnMobile ? 'mobile-hidden' : ''}`}
      aria-label="Conversation"
    >
      <div className="zone-header">
        <div>
          <h2 className="zone-title">
            {activeTicket ? activeTicket.subject : 'Conversation Stage'}
          </h2>
          <div className="zone-subtitle">
            {customer
              ? `${customer.company} · ${customer.location} · bank:${customer.bank_id}`
              : 'Select a customer'}
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <button
            type="button"
            className={`btn-ghost ${xrayEnabled ? 'active-amber' : ''}`}
            onClick={onToggleXray}
            title="Toggle Memory X-Ray highlights (Shortcut: X)"
          >
            X-Ray {xrayEnabled ? 'ON' : 'OFF'} <kbd className="kbd-hint">X</kbd>
          </button>
          {activeTicket && (
            <span className="status-chip">{activeTicket.status.toUpperCase()}</span>
          )}
        </div>
      </div>

      {/* 5. Contradiction Alert Banner */}
      {pendingContradictions.map((ctr) => (
        <div key={ctr.id} className="contradiction-banner" role="alert">
          <div className="contradiction-title">
            Contradiction Alert · {ctr.field_name}
          </div>
          <div className="contradiction-diff">
            Stored memory says <strong>{ctr.existing_fact}</strong>, but customer claimed{' '}
            <strong>{ctr.new_claim}</strong>. Which is true?
          </div>
          <div className="contradiction-actions">
            <button
              type="button"
              className="btn-ghost active-amber"
              disabled={resolvingId === ctr.id}
              onClick={() => void handleResolve(ctr.id, 'use_new')}
            >
              Update to New
            </button>
            <button
              type="button"
              className="btn-ghost"
              disabled={resolvingId === ctr.id}
              onClick={() => void handleResolve(ctr.id, 'keep_existing')}
            >
              Keep Existing
            </button>
          </div>
        </div>
      ))}

      <div className="chat-scroll" ref={scrollRef}>
        {messages.map((msg) => {
          const selectedSpan = selectedSpanByMsg[msg.id] ?? null
          const ttData = activeTimeTravelMsgId === msg.id ? timeTravelMap[msg.id] : undefined
          return (
            <article key={msg.id} className={`msg-card ${msg.role}`}>
              <div className="msg-meta-row">
                <span className="msg-role-tag">
                  {msg.role === 'customer' ? customer?.name ?? 'Customer' : 'EchoDesk Agent'}
                </span>
                <span>{formatTime(msg.created_at)}</span>
              </div>

              <p className="msg-text">
                {msg.role === 'agent'
                  ? renderXRayText(
                      msg.content,
                      msg.xray_spans,
                      xrayEnabled,
                      selectedSpan,
                      (span) => {
                        const toggleOff =
                          selectedSpan?.phrase === span.phrase &&
                          selectedSpan?.memory_id === span.memory_id
                        setSelectedSpanByMsg((prev) => ({
                          ...prev,
                          [msg.id]: toggleOff ? null : span,
                        }))
                        onHighlightMemory(toggleOff ? [] : [span.memory_id])
                      },
                    )
                  : msg.content}
              </p>

              {/* 1. Memory X-Ray Popover */}
              {xrayEnabled && selectedSpan && (
                <div className="xray-popover">
                  <div className="xray-popover-head">
                    <span>Memory X-Ray · {selectedSpan.memory_type}</span>
                    <span>
                      {selectedSpan.memory_date
                        ? new Date(selectedSpan.memory_date).toLocaleDateString()
                        : 'Undated'}
                    </span>
                  </div>
                  <div>{selectedSpan.memory_text}</div>
                </div>
              )}

              {/* 2. Time-Travel Side-by-Side Comparison */}
              {ttData && (
                <div className="timetravel-grid">
                  <div className="tt-pane mem-on">
                    <span className="tt-label">
                      Memory ON ({ttData.memories_used_count} recalled)
                    </span>
                    <div className="msg-text" style={{ fontSize: 13 }}>
                      {ttData.memory_on_reply}
                    </div>
                  </div>
                  <div className="tt-pane">
                    <span className="tt-label">Memory OFF (Stateless)</span>
                    <div className="msg-text" style={{ fontSize: 13, color: 'var(--paper-300)' }}>
                      {ttData.memory_off_reply}
                    </div>
                  </div>
                </div>
              )}

              {msg.role === 'agent' && (
                <div className="msg-actions">
                  <div className="feedback-group">
                    <span className="feedback-prompt">Did this fix it?</span>
                    <button
                      type="button"
                      disabled={feedbackBusyId === msg.id}
                      className={`btn-ghost worked ${msg.feedback_outcome === 'worked' ? 'selected' : ''}`}
                      onClick={() => void handleFeedback(msg.id, 'worked')}
                    >
                      Worked
                    </button>
                    <button
                      type="button"
                      disabled={feedbackBusyId === msg.id}
                      className={`btn-ghost failed ${msg.feedback_outcome === 'failed' ? 'selected' : ''}`}
                      onClick={() => void handleFeedback(msg.id, 'failed')}
                    >
                      Failed
                    </button>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    {msg.xray_spans.length > 0 && (
                      <span className="zone-subtitle">
                        {msg.xray_spans.length} X-Ray {msg.xray_spans.length === 1 ? 'link' : 'links'}
                      </span>
                    )}
                    <button
                      type="button"
                      className={`btn-ghost ${activeTimeTravelMsgId === msg.id ? 'active-amber' : ''}`}
                      disabled={ttBusyId === msg.id}
                      onClick={() => void handleTimeTravel(msg.id)}
                      title="Compare reply with Memory OFF (Shortcut: T for latest)"
                    >
                      {ttBusyId === msg.id
                        ? 'Replaying…'
                        : activeTimeTravelMsgId === msg.id
                          ? 'Hide Time-Travel'
                          : 'Time-Travel'}
                    </button>
                  </div>
                </div>
              )}
            </article>
          )
        })}

        {errorMsg && (
          <div className="contradiction-banner" role="alert">
            <div className="contradiction-title">Notice</div>
            <div className="contradiction-diff">{errorMsg}</div>
          </div>
        )}
      </div>

      <div className="composer-wrap">
        <div className="composer-box">
          <textarea
            className="composer-textarea"
            placeholder={
              customer
                ? `Simulate a message from ${customer.name}… (Enter to send, Shift+Enter for newline)`
                : 'Select a customer to begin…'
            }
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                void handleSubmit()
              }
            }}
            disabled={!customer || sending}
          />
          <button
            type="button"
            className="btn-send"
            disabled={!customer || sending || !draft.trim()}
            onClick={() => void handleSubmit()}
          >
            {sending ? 'Recalling…' : 'Send'}
          </button>
        </div>
      </div>
    </section>
  )
}
