import { computed, inject, provide, type InjectionKey } from 'vue'
import { useRouter } from 'vue-router'
import { failure } from '../../shared/http/client'
import type { TerrainResult } from '../../components/dashboard/terrainGrid'
import type { Review } from '../review/useReview'
import { useCandidates, type Candidates } from './useCandidates'
import { handoffService } from './handoffService'

const key: InjectionKey<Candidates> = Symbol('candidates')
export function candidateBoard() {
  const board = inject(key)
  if (!board) throw new Error('选点面板需要地形工作台。')
  return board
}

export function provideCandidates(review: Review, report: () => TerrainResult | null, history: () => number | null) {
  const router = useRouter()
  const source = computed(() => {
    const data = report(), id = history()
    if (!data || !id) return
    return { history_id: id, snapshot_id: data.snapshot_id, source_revision: data.revision,
      branch_id: review.current?.branch_id ?? null, revision: review.current?.revision ?? null }
  })
  const board = useCandidates(handoffService, { source: () => source.value, failure,
    enter: handoff => router.push({ name: 'map-analysis', query: { handoff } }) })
  provide(key, board)
  return board
}
