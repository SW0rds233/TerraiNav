import { verifyLocal } from '../detail/verifyLocal.ts'
import { verifyEvidence, verifyRegistration, type TerrainResult } from '../../components/dashboard/terrainGrid.ts'
import type { ReviewView } from './reviewTypes'

export function verifyProjection(source: TerrainResult, result: TerrainResult) {
  verifyRegistration(result, { ...source.bounds, rows: source.rows, cols: source.cols,
    start_point: source.start_point.join(',') }, source.snapshot_id)
  verifyEvidence(result, source.evidence.profile, source.revision)
  verifyLocal(result)
  if (source.upload_url !== result.upload_url || source.image_size.join() !== result.image_size.join() ||
      source.cells.some((cell, index) => cell.image_digest !== result.cells[index]?.image_digest ||
        cell.model_status !== result.cells[index]?.model_status)) {
    throw new Error('复核版的原图或初判状态与来源不符。')
  }
}

export function verifyCopy(source: TerrainResult, historyId: number, view: ReviewView, id?: string, revision?: number) {
  if (view.history_id !== historyId || view.source_revision !== source.revision ||
      (id && view.branch_id !== id) || view.revision !== (revision ?? view.head) ||
      !Number.isInteger(view.head) || view.head < view.revision || view.revision < 1) {
    throw new Error('复核副本或版本不匹配，请重新读取。')
  }
  verifyProjection(source, view.result)
}
