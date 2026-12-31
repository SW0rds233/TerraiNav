import { request } from '../review/reviewService'
import { service } from '../../shared/http/client'
import type { CandidateBoard, Handoff, Source, Choice, DraftResponse } from './types'

const url = service + '/api/inspection_handoffs'
export const handoffService = {
  async catalog(source: Source, signal: AbortSignal) {
    return (await request<{ catalog: CandidateBoard }>(url + '/catalog', signal, { source })).catalog
  },
  async create(source: Source, choices: Choice[], signal: AbortSignal) {
    return (await request<{ handoff: Handoff }>(url, signal, { source, choices })).handoff
  },
  async get(id: string, signal: AbortSignal) {
    if (!/^[a-f0-9]{64}$/.test(id)) throw new Error('无效的选点编号。')
    return request<DraftResponse>(url + '/' + id, signal)
  },
}
