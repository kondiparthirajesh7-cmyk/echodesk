import type {
  BriefingBundleOut,
  ChatResponse,
  ConstellationOut,
  ContradictionOut,
  CustomerDetail,
  CustomerSummary,
  FeedbackResponse,
  ForgetMeResponse,
  HealthResponse,
  TimeTravelResponse,
} from '../types/echodesk'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  })
  if (!res.ok) {
    let message = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (body?.detail) message = String(body.detail)
    } catch {
      // keep default status message
    }
    throw new Error(message)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<HealthResponse>('/api/health'),
  listCustomers: () => request<CustomerSummary[]>('/api/customers'),
  getCustomer: (id: string) => request<CustomerDetail>(`/api/customers/${id}`),
  getBriefing: (id: string) => request<BriefingBundleOut>(`/api/customers/${id}/briefing`),
  getConstellation: (id: string) => request<ConstellationOut>(`/api/customers/${id}/constellation`),
  sendChat: (customerId: string, message: string, ticketId?: string) =>
    request<ChatResponse>('/api/chat', {
      method: 'POST',
      body: JSON.stringify({ customer_id: customerId, message, ticket_id: ticketId }),
    }),
  submitFeedback: (messageId: string, outcome: 'worked' | 'failed', solutionLabel?: string) =>
    request<FeedbackResponse>(`/api/messages/${messageId}/feedback`, {
      method: 'POST',
      body: JSON.stringify({ outcome, solution_label: solutionLabel }),
    }),
  timeTravel: (messageId: string) =>
    request<TimeTravelResponse>(`/api/messages/${messageId}/time-travel`, {
      method: 'POST',
    }),
  resolveContradiction: (contradictionId: string, choice: 'use_new' | 'keep_existing') =>
    request<ContradictionOut>(`/api/contradictions/${contradictionId}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ choice }),
    }),
  forgetMe: (customerId: string) =>
    request<ForgetMeResponse>(`/api/customers/${customerId}/memory`, {
      method: 'DELETE',
    }),
}
