import axios from 'axios'
import { accountHeaders, service } from '@/shared/http/client'
import { request } from '../review/reviewService'
import type { LocalPlan, Mask, Match, RegionSource, Study, StudyOptions } from './localTypes'

const root = (id: string) => service + '/api/reviews/' + encodeURIComponent(id)
export const localService = {
  async match(id: string, base_revision: number, mask: Mask, signal: AbortSignal) {
    return (await request<{ match: Match }>(root(id)+'/regions/match', signal, { base_revision, ...mask })).match
  },
  async sources(id: string, signal: AbortSignal) {
    return (await request<{ sources: RegionSource[] }>(root(id)+'/regions/sources', signal)).sources
  },
  async plan(id: string, base_revision: number, data: StudyOptions, token: string, signal: AbortSignal) {
    return request<{ plan: LocalPlan; study: Study | null }>(root(id)+'/refinements/plan', signal,
      { ...data, base_revision }, token)
  },
  async perform(id: string, action: 'start' | 'step' | 'pause', body: object, token: string, signal: AbortSignal) {
    return (await request<{ study: Study }>(root(id)+'/refinements/'+action, signal, body, token)).study
  },
  async image(id: string, key: string, signal: AbortSignal) {
    const { data } = await axios.get<Blob>(root(id)+'/refinements/'+encodeURIComponent(key)+'/image',
      { headers: accountHeaders(), responseType: 'blob', signal, timeout: 30000 })
    if (data.type !== 'image/png') throw new Error('精查影像无法核验。')
    return data
  },
}
