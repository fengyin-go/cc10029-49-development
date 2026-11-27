/** 观摩取证接口：日期/节次工作表、发起取证、冲突待办与完成。 */
import { request } from './client'

export type EvidenceItem = {
  id: number
  sessionId: number
  type: string
  title: string
  summary: string
  collector: string
  recordedAt: string
  status: string
  adoptable: boolean
  adoptedTodoId: number | null
  adoptedBy: string
  adoptedAt: string
  conflictNote: string
}

export type SessionBrief = {
  id: number
  教师姓名: string
  课程名称: string
  授课日期: string
  观摩节次: string
  sessionType: string
  sessionKey: string
}

export type ConflictOption = {
  choice: 'original' | 'makeup'
  label: string
  allowed: boolean
  reason: string
}

export type TodoConflict = {
  hard: boolean
  canContinueWithOriginal: boolean
  requiredAction: string
  summary: string
  reasons: string[]
  makeupSession: SessionBrief | null
  resolvedChoice: string
  resolvedBy: string
  resolvedAt: string
  options: ConflictOption[]
}

export type EvidenceTodo = {
  id: number
  feedbackId: number
  sessionId: number
  sessionKey: string
  session: SessionBrief | null
  evidenceIds: number[]
  observer: string
  signer: string
  status: string
  completedBy: string
  completedAt: string
  openedCount: number
  lastOpenedBy: string
  lastOpenedAt: string
  syncedTo: string
  feedbackStatus: string
  feedbackSignedSessionId: number | null
  hasConflict: boolean
  conflict: TodoConflict | null
  evidence?: EvidenceItem[]
}

export type EvidenceSession = {
  id: number
  sessionKey: string
  教师姓名: string
  课程名称: string
  授课日期: string
  观摩节次: string
  periodOrder: number
  教室编号: string
  观摩人员: string
  评分等级: string
  亮点摘要: string
  status: string
  sessionType: string
  makeupOf: number | null
  originalSession: SessionBrief | null
  makeupReason: string
  evidence: EvidenceItem[]
  adoptableEvidence: EvidenceItem[]
  adoptedEvidenceIds: number[]
  feedbackIds: number[]
  activeTodo: EvidenceTodo | null
  todos: EvidenceTodo[]
}

export type EvidenceBoard = {
  date: string | null
  days: { date: string; sessionCount: number; sessions: EvidenceSession[] }[]
  summary: {
    sessionCount: number
    evidenceCount: number
    adoptableCount: number
    openTodoCount: number
    conflictTodoCount: number
  }
  todos: EvidenceTodo[]
}

export type OpenTodoResult = {
  todo: EvidenceTodo
  message: string
  canContinueWithOriginal: boolean
  mustSwitchToMakeup: boolean
  conflict: TodoConflict | null
}

export type MutateResult = {
  message: string
  todo?: EvidenceTodo
  syncedEvidence?: number[]
  syncedTo?: string
  feedbackUpdated?: boolean
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  const payload = (await response.json()) as T & { detail?: string }
  if (!response.ok) throw new Error(payload.detail ?? `接口返回 ${response.status}，数据未更新`)
  return payload
}

export async function loadEvidenceBoard(date = ''): Promise<EvidenceBoard> {
  const query = date ? `?date=${encodeURIComponent(date)}` : ''
  const response = await request(`/api/observation-evidence/board${query}`)
  if (!response.ok) throw new Error('取证工作表读取失败')
  return await response.json()
}

export async function collectEvidence(
  sessionId: number,
  evidenceIds: number[],
  observer: string,
): Promise<MutateResult> {
  return postJson(`/api/observation-evidence/sessions/${sessionId}/collect`, { evidenceIds, observer })
}

export async function openEvidenceTodo(todoId: number, actor: string): Promise<OpenTodoResult> {
  return postJson(`/api/observation-evidence/todos/${todoId}/open`, { actor })
}

export async function chooseEvidence(
  todoId: number,
  choice: 'original' | 'makeup',
  actor: string,
): Promise<MutateResult> {
  return postJson(`/api/observation-evidence/todos/${todoId}/choose`, { choice, actor })
}

export async function completeEvidenceTodo(todoId: number, actor: string): Promise<MutateResult> {
  return postJson(`/api/observation-evidence/todos/${todoId}/complete`, { actor })
}

export async function markMakeupConflict(makeupSessionId: number): Promise<MutateResult> {
  return postJson(`/api/observation-evidence/makeup/${makeupSessionId}/mark-conflict`, {})
}
