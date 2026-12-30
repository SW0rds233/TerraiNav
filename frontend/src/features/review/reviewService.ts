import axios from 'axios'
import { accountHeaders, service } from '@/shared/http/client'
import type { Branch, Draft, Edit, Preview, Proposal, RejudgeItem, RequestPlan, ReviewView, SendPlan } from './reviewTypes'

const root = service + '/api'
const copy = (id: string) => root + '/reviews/' + encodeURIComponent(id)
const copies = (history: number) => root + '/history/' + history + '/reviews'

export async function request<T>(url: string, signal: AbortSignal, data?: object, modelSession?: string, method?: 'PUT'): Promise<T> {
  const headers = modelSession ? { ...accountHeaders(), 'X-Session-Token': modelSession } : accountHeaders()
  const response = await axios.request({ url, signal, data, headers,
    method: method ?? (data ? 'POST' : 'GET'), timeout: modelSession ? 480000 : 90000 })
  if (!response.data.success) throw new Error(response.data.error || '复核请求未完成')
  return response.data
}

export const reviewService = {
  async list(history: number, signal: AbortSignal) {
    return (await request<{ branches: Branch[] }>(copies(history), signal)).branches
  },
  async fork(history: number, request_id: string, signal: AbortSignal) {
    return (await request<{ view: ReviewView }>(copies(history), signal, { request_id })).view
  },
  async get(id: string, revision: number | undefined, signal: AbortSignal) {
    const url = copy(id) + (revision ? '?revision=' + revision : '')
    return (await request<{ view: ReviewView }>(url, signal)).view
  },
  async draft(id: string, base_revision: number, edits: Edit[], generation: number, signal: AbortSignal) {
    return (await request<{ draft: Draft }>(copy(id) + '/draft', signal,
      { edits, base_revision, generation }, undefined, 'PUT')).draft
  },
  async preview(id: string, body: Proposal, signal: AbortSignal) {
    return (await request<{ preview: Preview }>(copy(id) + '/preview', signal, body)).preview
  },
  async apply(id: string, body: Proposal, preview_id: string, request_id: string, signal: AbortSignal) {
    return (await request<{ view: ReviewView }>(copy(id) + '/apply', signal,
      { ...body, preview_id, request_id })).view
  },
  async plan(id: string, body: RequestPlan, session: string, signal: AbortSignal) {
    return (await request<{ plan: SendPlan }>(copy(id) + '/rejudge/plan', signal, body, session)).plan
  },
  async ask(id: string, body: RequestPlan & { send_ids: number[] }, plan_id: string, request_id: string, session: string, signal: AbortSignal) {
    return (await request<{ items: RejudgeItem[]; base_revision: number }>(copy(id) + '/rejudge',
      signal, { ...body, plan_id, request_id }, session))
  },
}
