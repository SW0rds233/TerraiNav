import { computed, reactive, ref, type Ref } from 'vue'
import type { fieldService } from './service'
import type { Timing } from './types'
import { beijingMinute, makeStep, readyExecution, type Action, type Command, type Progress } from './execution.ts'

export function useExecution(run: string, api: typeof fieldService, saving: Ref<boolean>, timing: Ref<Timing | null>) {
  const view = ref(readyExecution())
  const command = ref<Command | null>(null), error = ref('')
  const stale = computed(() => !!command.value && command.value.revision !== view.value.revision)

  function apply(data: Progress) {
    timing.value = data.timing
    view.value = data.execution ?? readyExecution()
  }
  function manual(actual: Timing) {
    timing.value = actual
    view.value = { ...readyExecution(), state:'completed', revision:1, manual:true,
      finished:actual.visits.map(v => v.point) }
  }
  function open(action: Action, visits: number[]) {
    if (command.value || saving.value) return
    const last = view.value.events.at(-1)?.at ?? ''
    const now = beijingMinute()
    command.value = makeStep(view.value, visits, action, last > now ? last : now)
    error.value = ''
  }
  function close() {
    if (saving.value) return
    command.value = null
    error.value = ''
  }
  async function submit() {
    if (!command.value || stale.value || saving.value) return
    saving.value = true
    error.value = ''
    try {
      apply(await api.advance(run, { ...command.value }))
      command.value = null
    } catch (e) {
      const current: Progress | undefined = api.conflict(e)
      if (current?.execution) apply(current)
      error.value = api.failure(e)
    } finally { saving.value = false }
  }
  return reactive({ view, command, error, stale, apply, manual, open, close, submit })
}
