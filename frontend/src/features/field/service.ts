import axios from 'axios'
import { requestError, runs } from '../../components/dashboard/inspectionHistory'
import type { Facility } from '../../components/dashboard/facilities'
import type { Command, Progress } from './execution'
import type { Assigned, Check, FieldRecord, TimeInput, Timing } from './types'

export const fieldService = {
  async load(id: string, activate: boolean, signal: AbortSignal) {
    return (await runs.request<FieldRecord>({
      url: id + '/field', method: activate ? 'post' : 'get', signal,
    })).data
  },
  async save(id: string, key: number, check: Check) {
    return (await runs.put<Assigned>(id + '/issues/' + key, check)).data
  },
  async advance(id: string, command: Command) {
    return (await runs.put<Progress>(id + '/execution', command)).data
  },
  async timing(id: string, input: TimeInput) {
    return (await runs.put<Timing>(id + '/timing', input)).data
  },
  async promote(id: string, point: number, name: string, items: string) {
    return (await runs.post<Facility>(id + '/temporary/' + point + '/promote', { name, items })).data
  },
  async report(id: string) {
    const { data } = await runs.get<string>(id + '/report', { responseType:'text' })
    if (!data.startsWith('<!doctype html>')) throw new Error('未获得完整的核验报告。')
    const url = URL.createObjectURL(new Blob([data], { type:'text/html;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'TerraiNav-' + id + '.html'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 30000)
  },
  conflict(e: unknown) {
    return axios.isAxiosError(e) && e.response?.status === 409 ? e.response.data?.current : undefined
  },
  failure: requestError,
}
