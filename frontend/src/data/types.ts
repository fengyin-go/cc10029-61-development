/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult<T = EntryRow> = {
  items: T[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow
}

/** 跨学期交接检索结果行：在任务字段之外附带原会期与办理资格判定。 */
export type CarriedRow = EntryRow & {
  原会期: string
  会议主题: string
  原纪要状态: string
  交接单: number | null
  交接单状态: string
  接任教师: string
  交接材料: string
  接续任务: string
  资格阶段: string
  原人可提交材料: boolean
  接任人可继续执行: boolean
  办理资格提示: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
