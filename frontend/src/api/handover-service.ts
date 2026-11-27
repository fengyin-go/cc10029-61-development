import { request } from './client'
import type { ActionResult, CarriedRow, PageResult } from '@/data/types'

type CarriedFilters = {
  course?: string
  meetingId?: number | null
  status?: string
  keyword?: string
}

/** 跨学期决议检索：只返回上一学期遗留的未办项，已结案纪要不入结果。 */
export async function searchCarried(filters: CarriedFilters = {}): Promise<PageResult<CarriedRow>> {
  const params = new URLSearchParams()
  if (filters.course) params.set('course', filters.course)
  if (filters.meetingId) params.set('meeting_id', String(filters.meetingId))
  if (filters.status) params.set('status', filters.status)
  if (filters.keyword) params.set('keyword', filters.keyword)
  const response = await request(`/api/handover/carried?${params.toString()}`)
  if (!response.ok) throw new Error('跨学期决议检索失败')
  return await response.json()
}

/** 凭原决议生成接续待办（创建交接单）；冲突时后端返回 409，错误消息直接展示。 */
export async function createHandover(values: Record<string, string>): Promise<ActionResult> {
  const response = await request('/api/handover', {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  const payload = (await response.json()) as ActionResult & { detail?: string }
  if (!response.ok) {
    throw new Error(payload.detail || '接续待办生成失败')
  }
  return payload
}

/** 交接动作；提交交接材料时 remark 即本阶段交接说明。 */
export async function handoverAction(
  id: number,
  action: string,
  remark?: string,
): Promise<ActionResult> {
  const response = await request(`/api/handover/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, remark }),
  })
  const payload = (await response.json()) as ActionResult & { detail?: string }
  if (!response.ok) {
    throw new Error(payload.detail || '交接操作失败')
  }
  if (!payload.ok) throw new Error(payload.message)
  return payload
}
