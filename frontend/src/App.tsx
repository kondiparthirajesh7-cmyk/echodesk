import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from './api/client'
import { BriefingPanel } from './components/BriefingPanel'
import { ConversationStage } from './components/ConversationStage'
import { MemoryConstellation } from './components/MemoryConstellation'
import { TopBar } from './components/TopBar'
import type {
  BriefingBundleOut,
  ConstellationOut,
  CustomerDetail,
  CustomerSummary,
  HealthResponse,
  TimeTravelResponse,
} from './types/echodesk'

type MobileZone = 'constellation' | 'conversation' | 'briefing'

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [customers, setCustomers] = useState<CustomerSummary[]>([])
  const [activeId, setActiveId] = useState<string>('')
  const [customerDetail, setCustomerDetail] = useState<CustomerDetail | null>(null)
  const [briefing, setBriefing] = useState<BriefingBundleOut | null>(null)
  const [constellation, setConstellation] = useState<ConstellationOut | null>(null)
  const [highlightedMemoryIds, setHighlightedMemoryIds] = useState<string[]>([])
  const [xrayEnabled, setXrayEnabled] = useState(true)
  const [activeTimeTravelMsgId, setActiveTimeTravelMsgId] = useState<string | null>(null)
  const [timeTravelMap, setTimeTravelMap] = useState<Record<string, TimeTravelResponse>>({})
  const [dissolving, setDissolving] = useState(false)
  const [sending, setSending] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [mobileZone, setMobileZone] = useState<MobileZone>('conversation')
  const [showShortcuts, setShowShortcuts] = useState(false)

  const loadCustomerWorkspace = useCallback(async (id: string) => {
    setErrorMsg(null)
    const [detail, brief, graph] = await Promise.all([
      api.getCustomer(id),
      api.getBriefing(id),
      api.getConstellation(id),
    ])
    setCustomerDetail(detail)
    setBriefing(brief)
    setConstellation(graph)
    const latestAgent = [...(detail.tickets?.[0]?.messages ?? [])]
      .reverse()
      .find((m) => m.role === 'agent')
    if (latestAgent) {
      const ids = latestAgent.xray_spans.map((s) => s.memory_id)
      setHighlightedMemoryIds(ids)
    } else {
      setHighlightedMemoryIds([])
    }
  }, [])

  useEffect(() => {
    void (async () => {
      try {
        const [h, list] = await Promise.all([api.health(), api.listCustomers()])
        setHealth(h)
        setCustomers(list)
        if (list.length > 0) {
          setActiveId(list[0].id)
          await loadCustomerWorkspace(list[0].id)
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : 'Failed to load EchoDesk backend')
      }
    })()
  }, [loadCustomerWorkspace])

  const handleSelectCustomer = useCallback(
    (id: string) => {
      setActiveId(id)
      setActiveTimeTravelMsgId(null)
      void loadCustomerWorkspace(id)
    },
    [loadCustomerWorkspace],
  )

  const latestAgentMsgId = useMemo(() => {
    const msgs = customerDetail?.tickets?.[0]?.messages ?? []
    const last = [...msgs].reverse().find((m) => m.role === 'agent')
    return last?.id ?? null
  }, [customerDetail])

  const handleToggleTimeTravel = useCallback(
    async (messageId: string) => {
      if (activeTimeTravelMsgId === messageId) {
        setActiveTimeTravelMsgId(null)
        return
      }
      if (timeTravelMap[messageId]) {
        setActiveTimeTravelMsgId(messageId)
        return
      }
      setErrorMsg(null)
      try {
        const res = await api.timeTravel(messageId)
        setTimeTravelMap((prev) => ({ ...prev, [messageId]: res }))
        setActiveTimeTravelMsgId(messageId)
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : 'Time-Travel replay failed')
      }
    },
    [activeTimeTravelMsgId, timeTravelMap],
  )

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null
      const typing =
        target?.tagName === 'TEXTAREA' || target?.tagName === 'INPUT' || target?.isContentEditable
      if (e.key === 'Escape') {
        setShowShortcuts(false)
        return
      }
      if (typing) return

      if (e.key === '?') {
        e.preventDefault()
        setShowShortcuts((prev) => !prev)
      } else if (e.key === '1' || e.key === '2' || e.key === '3') {
        const idx = Number(e.key) - 1
        if (customers[idx]) {
          handleSelectCustomer(customers[idx].id)
        }
      } else if (e.key.toLowerCase() === 'x') {
        setXrayEnabled((prev) => !prev)
      } else if (e.key.toLowerCase() === 't' && latestAgentMsgId) {
        void handleToggleTimeTravel(latestAgentMsgId)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [customers, handleSelectCustomer, latestAgentMsgId, handleToggleTimeTravel])

  async function handleSendMessage(message: string) {
    if (!activeId) return
    setSending(true)
    setErrorMsg(null)
    try {
      const res = await api.sendChat(activeId, message, customerDetail?.tickets?.[0]?.id)
      const [list] = await Promise.all([api.listCustomers(), loadCustomerWorkspace(activeId)])
      setCustomers(list)
      const recalledIds = [
        ...res.recalled_memories.map((m) => m.id),
        ...res.agent_message.xray_spans.map((s) => s.memory_id),
      ]
      setHighlightedMemoryIds([...new Set(recalledIds)])
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to send message')
    } finally {
      setSending(false)
    }
  }

  async function handleSubmitFeedback(messageId: string, outcome: 'worked' | 'failed') {
    if (!activeId) return
    setErrorMsg(null)
    try {
      await api.submitFeedback(messageId, outcome)
      await loadCustomerWorkspace(activeId)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to save feedback')
    }
  }

  async function handleResolveContradiction(
    contradictionId: string,
    choice: 'use_new' | 'keep_existing',
  ) {
    if (!activeId) return
    setErrorMsg(null)
    try {
      await api.resolveContradiction(contradictionId, choice)
      const [list] = await Promise.all([api.listCustomers(), loadCustomerWorkspace(activeId)])
      setCustomers(list)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to resolve contradiction')
    }
  }

  async function handleForgetMe() {
    if (!activeId) return
    setErrorMsg(null)
    setDissolving(true)
    try {
      await new Promise((r) => setTimeout(r, 850))
      await api.forgetMe(activeId)
      const [list] = await Promise.all([api.listCustomers(), loadCustomerWorkspace(activeId)])
      setCustomers(list)
      setHighlightedMemoryIds([])
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to delete customer memory bank')
    } finally {
      setDissolving(false)
    }
  }

  return (
    <div className="echo-shell">
      <TopBar
        customers={customers}
        activeCustomerId={activeId}
        onSelectCustomer={handleSelectCustomer}
        health={health}
        onOpenShortcuts={() => setShowShortcuts(true)}
      />

      <div className="mobile-zone-bar" role="tablist" aria-label="Workspace zones">
        {(['constellation', 'conversation', 'briefing'] as MobileZone[]).map((zone) => (
          <button
            key={zone}
            type="button"
            role="tab"
            aria-selected={mobileZone === zone}
            className={`mobile-zone-btn ${mobileZone === zone ? 'active' : ''}`}
            onClick={() => setMobileZone(zone)}
          >
            {zone}
          </button>
        ))}
      </div>

      <main className="workspace-grid">
        <MemoryConstellation
          constellation={constellation}
          highlightedMemoryIds={highlightedMemoryIds}
          dissolving={dissolving}
          hiddenOnMobile={mobileZone !== 'constellation'}
        />

        <ConversationStage
          customer={customerDetail}
          contradictions={briefing?.contradictions ?? []}
          xrayEnabled={xrayEnabled}
          activeTimeTravelMsgId={activeTimeTravelMsgId}
          timeTravelMap={timeTravelMap}
          sending={sending}
          errorMsg={errorMsg}
          hiddenOnMobile={mobileZone !== 'conversation'}
          onToggleXray={() => setXrayEnabled((prev) => !prev)}
          onHighlightMemory={setHighlightedMemoryIds}
          onToggleTimeTravel={handleToggleTimeTravel}
          onResolveContradiction={handleResolveContradiction}
          onSendMessage={handleSendMessage}
          onSubmitFeedback={handleSubmitFeedback}
        />

        <BriefingPanel
          briefing={briefing}
          memoryWipedAt={customerDetail?.memory_wiped_at ?? null}
          hiddenOnMobile={mobileZone !== 'briefing'}
          onForgetMe={handleForgetMe}
        />
      </main>

      {showShortcuts && (
        <div
          className="echo-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Keyboard shortcuts"
          onClick={() => setShowShortcuts(false)}
        >
          <div className="echo-modal" onClick={(e) => e.stopPropagation()}>
            <div className="zone-header" style={{ padding: '0 0 12px 0' }}>
              <h2 className="zone-title">Keyboard Shortcuts</h2>
              <button type="button" className="btn-ghost" onClick={() => setShowShortcuts(false)}>
                Esc
              </button>
            </div>
            <div className="shortcut-row">
              <span>Switch demo customer</span>
              <span>
                <kbd className="kbd-hint">1</kbd> <kbd className="kbd-hint">2</kbd>{' '}
                <kbd className="kbd-hint">3</kbd>
              </span>
            </div>
            <div className="shortcut-row">
              <span>Toggle Memory X-Ray</span>
              <kbd className="kbd-hint">X</kbd>
            </div>
            <div className="shortcut-row">
              <span>Toggle Time-Travel (latest reply)</span>
              <kbd className="kbd-hint">T</kbd>
            </div>
            <div className="shortcut-row">
              <span>Send message</span>
              <kbd className="kbd-hint">Enter</kbd>
            </div>
            <div className="shortcut-row">
              <span>Toggle this help</span>
              <kbd className="kbd-hint">?</kbd>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
export default App
