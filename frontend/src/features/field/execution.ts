import type { Timing } from './types'

export const phases = { ready:'待出发', running:'执行中', paused:'已暂停', completed:'已返程', cancelled:'已取消' }
export const verbs = {
  start:'出发', arrive:'到站', finish:'离站', skip:'跳过本站', pause:'暂停', resume:'继续执行',
  return:'返回起点', cancel:'取消任务',
}
export type Action = keyof typeof verbs
export type Step = { action: Action; point: number | null; at: string; note: string }
export type Command = Step & { revision: number }
export interface Execution {
  state: keyof typeof phases
  revision: number
  events: Step[]
  current: number | null
  finished: number[]
  skipped: number[]
  manual: boolean
}
export interface Progress { execution: Execution; timing: Timing | null }

export function readyExecution(): Execution {
  return { state:'ready', revision:0, events:[], current:null, finished:[], skipped:[], manual:false }
}

export function beijingMinute(epoch = Date.now()) {
  return new Date(epoch + 8 * 3600000).toISOString().slice(0, 16)
}

export function station(view: Execution, visits: number[]) {
  if (view.state === 'completed' || view.state === 'cancelled') return null
  return view.current ?? visits[view.finished.length + view.skipped.length] ?? null
}

export function nextAction(view: Execution, visits: number[]): Action | null {
  if (view.state === 'ready') return 'start'
  if (view.state === 'paused') return 'resume'
  if (view.state !== 'running') return null
  if (view.current !== null) return 'finish'
  return station(view, visits) === null ? 'return' : 'arrive'
}

export function makeStep(view: Execution, visits: number[], action: Action, at: string, note = ''): Command {
  const point = ['arrive','finish','skip'].includes(action) ? station(view, visits) : null
  return { revision:view.revision, action, point, at, note }
}
