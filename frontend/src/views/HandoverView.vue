<template>
  <section class="page" data-module="handover">
    <header class="page-head">
      <div>
        <h2>跨学期决议交接</h2>
        <p class="page-desc">
          检索上一学期（{{ previousSemester }}）复盘会议遗留的未办决议，按原会期和课程筛选后凭原决议生成接续待办；
          上一学期已结案的纪要仍在「复盘会议」按原会期调阅，不进入本检索。
        </p>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">上学期未办项</span>
        <strong class="stat-value">{{ rows.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">交接进行中</span>
        <strong class="stat-value">{{ activeCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已完成接续</span>
        <strong class="stat-value">{{ finishedCount }}</strong>
      </article>
    </div>

    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>原会期（纪要ID）</span>
        <input v-model="meetingId" data-testid="filter-meeting" placeholder="如 101，留空查全部" />
      </label>
      <label class="filter-item">
        <span>关联课程</span>
        <input v-model="course" data-testid="filter-course" placeholder="按课程名称筛选" />
      </label>
      <label class="filter-item">
        <span>任务状态</span>
        <select v-model="status" data-testid="filter-status">
          <option value="">全部</option>
          <option value="待认领">待认领</option>
          <option value="执行中">执行中</option>
        </select>
      </label>
      <label class="filter-item">
        <span>关键词</span>
        <input v-model="keyword" data-testid="filter-keyword" placeholder="任务描述/教师" />
      </label>
      <button class="btn" data-testid="query" type="submit">检索未办项</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <p class="semester-tip">
      同名课程在两个学期均有任务：以下仅列出上学期遗留未完成项；本学期原生任务请到「诊改任务」模块查看。
    </p>

    <table class="data-table carried-table">
      <thead>
        <tr>
          <th>原会期/纪要</th>
          <th>关联课程</th>
          <th>遗留任务</th>
          <th>原认领教师</th>
          <th>任务状态</th>
          <th>交接阶段与办理资格</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`carried-row-${row.id}`">
          <td>
            <div class="meeting-cell">
              <strong>{{ row.会议主题 || `纪要 ${meetingRef(row.来源纪要)}` }}</strong>
              <span class="muted">{{ row.原会期 }}（{{ row.原纪要状态 }}）</span>
            </div>
          </td>
          <td>{{ row.关联课程 || '—' }}</td>
          <td>
            <div class="task-cell">
              <span>{{ row.任务描述 }}</span>
              <span class="muted">原任务 #{{ row.id }} · {{ row.承接方案 }}</span>
            </div>
          </td>
          <td>{{ row.原认领教师 || '无人认领' }}</td>
          <td><span class="status-tag">{{ row.status }}</span></td>
          <td>
            <span class="eligibility-tag" :class="eligibilityClass(row)">
              {{ row.资格阶段 }}
            </span>
            <p class="eligibility-hint">{{ row.办理资格提示 }}</p>
          </td>
          <td class="row-actions">
            <button
              v-if="!row.交接单"
              class="link"
              type="button"
              :data-testid="`create-handover-${row.id}`"
              @click="openCreate(row)"
            >
              生成接续待办
            </button>
            <button
              v-else-if="row.交接单状态 === '待交接' || row.交接单状态 === '交接中'"
              class="link"
              type="button"
              :data-testid="`material-${row.id}`"
              @click="row.原认领教师 ? openMaterial(row) : finishByCarried(row)"
            >
              {{ row.原认领教师 ? '提交交接材料' : '完成交接（无人认领）' }}
            </button>
            <button
              v-else
              class="link"
              type="button"
              disabled
              :title="row.办理资格提示"
            >
              已可领用
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td colspan="7" class="empty-state">没有上一学期的未办决议；已结案纪要请在复盘会议模块按原会期调阅。</td>
        </tr>
      </tbody>
    </table>

    <section class="handover-panel">
      <h3>交接单台账</h3>
      <p class="muted">回查原纪要仍显示当时认领的教师；交接期间同一任务只允许一位实际办理人。</p>
      <table class="data-table">
        <thead>
          <tr>
            <th>交接单</th>
            <th>原会期</th>
            <th>课程</th>
            <th>原认领教师</th>
            <th>接任教师</th>
            <th>交接材料</th>
            <th>接续任务</th>
            <th>状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in handovers" :key="String(item.id)" :data-testid="`handover-row-${item.id}`">
            <td>#{{ item.id }}</td>
            <td>{{ item.关联学期 }}</td>
            <td>{{ item.关联课程 || '—' }}</td>
            <td>{{ item.原认领教师 || '无人认领' }}</td>
            <td>{{ item.接任教师 }}</td>
            <td>{{ item.交接材料 || '—' }}</td>
            <td>{{ item.接续任务 || '待完成交接后生成' }}</td>
            <td><span class="status-tag">{{ item.status }}</span></td>
            <td class="row-actions">
              <button
                v-if="(item.status === '待交接' || item.status === '交接中') && item.原认领教师"
                class="link"
                type="button"
                @click="openMaterialById(item.id)"
              >
                提交材料
              </button>
              <button
                v-if="item.status === '交接中' || (item.status === '待交接' && !item.原认领教师)"
                class="link"
                type="button"
                :data-testid="`finish-${item.id}`"
                @click="finishHandover(item.id)"
              >
                完成交接
              </button>
              <button
                v-if="item.status === '待交接' || item.status === '交接中'"
                class="link danger"
                type="button"
                @click="cancelHandover(item.id)"
              >
                取消
              </button>
              <span v-else class="muted">已结案</span>
            </td>
          </tr>
          <tr v-if="!handovers.length">
            <td colspan="9" class="empty-state">暂无交接单。</td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- 生成接续待办 -->
    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>凭原决议生成接续待办</h3>
        <div class="modal-source">
          <p><strong>原会期：</strong>{{ createForm.原会期 }}</p>
          <p><strong>原纪要：</strong>{{ createForm.原纪要 }}</p>
          <p><strong>关联课程：</strong>{{ createForm.关联课程 }}</p>
          <p><strong>原认领教师：</strong>{{ createForm.原认领教师 || '无人认领' }}</p>
          <p><strong>遗留任务：</strong>{{ createForm.任务描述 }}</p>
        </div>
        <label class="create-field">
          <span>接任教师（新实际办理人）</span>
          <input v-model="createForm.接任教师" data-testid="successor" required />
        </label>
        <label class="create-field">
          <span>备注说明</span>
          <input v-model="createForm.备注说明" data-testid="handover-remark" placeholder="如：教研室调整责任人" />
        </label>
        <p class="muted">提交后来源任务进入交接冻结，同一任务只允许一位实际办理人。</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-handover" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '确认生成' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 提交交接材料 -->
    <div v-if="showMaterial" class="modal-backdrop" data-testid="material-modal">
      <form class="modal" @submit.prevent="submitMaterial">
        <h3>提交本阶段交接材料（交接单 #{{ materialForm.handoverId }}）</h3>
        <p class="muted">
          交接未完成前，仅原认领教师可提交材料；接任教师须在完成交接后才具备继续执行资格。
        </p>
        <label class="create-field">
          <span>交接材料说明</span>
          <textarea v-model="materialForm.remark" data-testid="material-remark" rows="4" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showMaterial = false">取消</button>
          <button class="btn primary" data-testid="submit-material" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '提交材料' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条上学期未办决议</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { createHandover, handoverAction, searchCarried } from '@/api/handover-service'
import { listEntries } from '@/api/backend-service'
import type { CarriedRow, EntryRow } from '@/data/types'

const previousSemester = '2026-春季'

const rows = ref<CarriedRow[]>([])
const handovers = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const submitting = ref(false)

const meetingId = ref('')
const course = ref('')
const status = ref('')
const keyword = ref('')

const showCreate = ref(false)
const showMaterial = ref(false)
const createForm = ref<Record<string, string>>({})
const materialForm = ref<{ handoverId: number; remark: string }>({ handoverId: 0, remark: '' })

const activeCount = computed(
  () => rows.value.filter((row) => row.交接单状态 === '待交接' || row.交接单状态 === '交接中').length,
)
const finishedCount = computed(() => rows.value.filter((row) => row.交接单状态 === '已完成').length)

function meetingRef(refText: string | number | boolean): string {
  return String(refText ?? '').replace('meeting:', '') || '—'
}

function eligibilityClass(row: CarriedRow): string {
  if (row.接任人可继续执行) return 'is-ready'
  if (row.交接单) return 'is-handing'
  return 'is-idle'
}

function resetFilters() {
  meetingId.value = ''
  course.value = ''
  status.value = ''
  keyword.value = ''
  void reload()
}

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await searchCarried({
      course: course.value.trim(),
      meetingId: meetingId.value.trim() ? Number(meetingId.value.trim()) : null,
      status: status.value,
      keyword: keyword.value.trim(),
    })
    rows.value = payload.items
    total.value = payload.total
    const handoverPage = await listEntries('handover')
    handovers.value = handoverPage.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '跨学期检索失败'
  }
}

function openCreate(row: CarriedRow) {
  createForm.value = {
    来源任务: String(row.id),
    原会期: String(row.原会期 ?? ''),
    原纪要: String(row.来源纪要 ?? ''),
    关联课程: String(row.关联课程 ?? ''),
    原认领教师: String(row.原认领教师 ?? ''),
    任务描述: String(row.任务描述 ?? ''),
    接任教师: '',
    备注说明: '',
  }
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await createHandover({
      来源任务: createForm.value.来源任务,
      接任教师: createForm.value.接任教师,
      备注说明: createForm.value.备注说明,
    })
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '接续待办生成失败'
  } finally {
    submitting.value = false
  }
}

function openMaterial(row: CarriedRow) {
  materialForm.value = { handoverId: Number(row.交接单), remark: '' }
  errorMessage.value = ''
  showMaterial.value = true
}

function openMaterialById(id: number) {
  materialForm.value = { handoverId: id, remark: '' }
  errorMessage.value = ''
  showMaterial.value = true
}

async function finishByCarried(row: CarriedRow) {
  if (!row.交接单) return
  await finishHandover(Number(row.交接单))
}

async function submitMaterial() {
  submitting.value = true
  errorMessage.value = ''
  try {
    await handoverAction(materialForm.value.handoverId, '提交交接材料', materialForm.value.remark)
    showMaterial.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '交接材料提交失败'
  } finally {
    submitting.value = false
  }
}

async function finishHandover(id: number) {
  errorMessage.value = ''
  try {
    const result = await handoverAction(id, '完成交接')
    errorMessage.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '交接完成失败'
  }
}

async function cancelHandover(id: number) {
  errorMessage.value = ''
  try {
    await handoverAction(id, '取消交接')
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '取消交接失败'
  }
}

onMounted(reload)
</script>

<style scoped>
.semester-tip {
  margin: 4px 0 12px;
  padding: 8px 12px;
  border-left: 3px solid #2563eb;
  background: #eff6ff;
  font-size: 13px;
  color: #1e40af;
}

.carried-table td {
  vertical-align: top;
}

.meeting-cell,
.task-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.muted {
  color: #64748b;
  font-size: 12px;
}

.status-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  background: #f1f5f9;
  font-size: 12px;
  color: #334155;
}

.eligibility-tag {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 12px;
  white-space: nowrap;
}

.eligibility-tag.is-idle {
  background: #f1f5f9;
  color: #475569;
}

.eligibility-tag.is-handing {
  background: #fef3c7;
  color: #92400e;
}

.eligibility-tag.is-ready {
  background: #dcfce7;
  color: #166534;
}

.eligibility-hint {
  margin: 6px 0 0;
  max-width: 320px;
  font-size: 12px;
  line-height: 1.5;
  color: #475569;
}

.handover-panel {
  margin-top: 28px;
}

.handover-panel h3 {
  margin-bottom: 6px;
}

.modal-source {
  padding: 10px 12px;
  margin-bottom: 12px;
  border-radius: 8px;
  background: #f8fafc;
  font-size: 13px;
}

.modal-source p {
  margin: 4px 0;
}

.create-field textarea {
  width: 100%;
  resize: vertical;
}

.link.danger {
  color: #b91c1c;
}

.link:disabled {
  color: #94a3b8;
  cursor: not-allowed;
}
</style>
