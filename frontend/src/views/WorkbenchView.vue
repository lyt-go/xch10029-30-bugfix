<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="meta.key === 'early_warning' || meta.key === 'displacement_data' || meta.key === 'displacement_correction'"
              class="link"
              type="button"
              :data-testid="`detail-${row.id}`"
              @click="openDetail(row)"
            >
              查看详情
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="pendingAction" class="modal-backdrop" data-testid="action-modal">
      <form class="modal" @submit.prevent="submitActionValues">
        <h3>{{ pendingAction.action }}：{{ pendingAction.row['受理号'] || pendingAction.row.id }}</h3>
        <label v-for="field in actionFields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="actionValues[field]" :data-testid="`action-value-${field}`" placeholder="填写要保留的路段，例如 靠河段" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="pendingAction = null">取消</button>
          <button class="btn primary" data-testid="submit-action" type="submit">确认{{ pendingAction.action }}</button>
        </div>
      </form>
    </div>

    <div v-if="detailRow" class="modal-backdrop" data-testid="detail-modal">
      <div class="modal detail-modal">
        <header class="page-head" style="margin-top: 0;">
          <h3 style="margin: 0;">{{ meta.entity }}详情</h3>
          <button class="btn" type="button" data-testid="close-detail" @click="detailRow = null">关闭</button>
        </header>
        <dl class="record-grid">
          <template v-for="field in meta.fields" :key="field">
            <dt>{{ field }}</dt>
            <dd>{{ detailRow[field] ?? '—' }}</dd>
          </template>
        </dl>

        <template v-if="detailRow['预警依据核算']">
          <h4>预警依据核算</h4>
          <div v-for="(evidence, index) in detailRow['预警依据核算']" :key="index" class="evidence-block" :data-testid="`evidence-${index}`">
            <p>
              <strong>{{ evidence['预警编号'] }}</strong>（{{ evidence['预警等级'] }}，{{ evidence['预警状态'] }}）
              —— {{ evidence['复核结论'] }}
            </p>
            <p class="status-legend">
              <span class="legend-item">有效路段：{{ (evidence['有效路段'] || []).join('、') || '无' }}</span>
              <span class="legend-item">撤回路段：{{ (evidence['失效路段'] || []).join('、') || '无' }}</span>
              <span class="legend-item">未证实路段：{{ (evidence['未证实路段'] || []).join('、') || '无' }}</span>
            </p>
            <table v-if="evidence['依据'] && evidence['依据'].length" class="data-table">
              <thead>
                <tr><th>来源类型</th><th>来源编号</th><th>监测段落</th><th>证据状态</th><th>说明</th><th>纠正单号</th></tr>
              </thead>
              <tbody>
                <tr v-for="(base, baseIndex) in evidence['依据']" :key="baseIndex">
                  <td>{{ base['来源类型'] }}</td>
                  <td>{{ base['来源编号'] }}</td>
                  <td>{{ base['监测段落'] }}</td>
                  <td>{{ base['状态'] }}</td>
                  <td>{{ base['依据说明'] }}</td>
                  <td>{{ base['纠正单号'] || '—' }}</td>
                </tr>
              </tbody>
            </table>
            <p v-for="(correction, correctionIndex) in evidence['关联纠正记录'] || []" :key="`c-${correctionIndex}`" class="error-text">
              纠正 {{ correction['纠正单号'] }}：{{ correction['关联位移编号'] }} {{ correction['纠正时间'] }}
              纠正为{{ correction['纠正后状态'] }}（{{ correction['状态'] }}）
            </p>
            <p v-if="evidence['原发布依据'] && evidence['原发布依据'].length">
              原公告采用的依据：
              <span v-for="(base, baseIndex) in evidence['原发布依据']" :key="`o-${baseIndex}`" class="legend-item">
                {{ base['来源类型'] }} {{ base['来源编号'] }}（{{ base['监测段落'] }}）；
              </span>
            </p>
          </div>
        </template>

        <template v-if="detailRow['位移纠正核对单']">
          <h4>位移纠正核对单</h4>
          <p class="page-desc">{{ detailRow['位移纠正核对单']['复核结论'] }}</p>
          <table v-if="detailRow['位移纠正核对单']['核对项'].length" class="data-table" data-testid="correction-checklist">
            <thead>
              <tr><th>纠正单号</th><th>位移编号</th><th>纠正动作</th><th>纠正时间</th><th>原状态</th><th>纠正后</th><th>影响路段</th><th>状态</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in detailRow['位移纠正核对单']['核对项']" :key="item['纠正单号']">
                <td>{{ item['纠正单号'] }}</td>
                <td>{{ item['关联位移编号'] }}</td>
                <td>{{ item['纠正动作'] }}</td>
                <td>{{ item['纠正时间'] }}</td>
                <td>{{ item['原位移状态'] }}</td>
                <td>{{ item['纠正后状态'] }}</td>
                <td>{{ item['影响路段'] }}</td>
                <td>{{ item['状态'] }}</td>
              </tr>
            </tbody>
          </table>
          <p v-else class="page-desc">暂无纠正记录。</p>
        </template>

        <template v-if="detailRow['派车核定']">
          <h4>派车核定</h4>
          <p data-testid="dispatch-conclusion">{{ detailRow['派车核定']['结论'] }}</p>
          <table class="data-table" data-testid="dispatch-adjudication">
            <thead>
              <tr><th>受理号</th><th>班组</th><th>有效范围</th><th>可派车</th><th>结论</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in detailRow['派车核定']['受理核算']" :key="item['受理号']">
                <td>{{ item['受理号'] }}</td>
                <td>{{ item['申请班组'] }}</td>
                <td>{{ item['有效范围'] }}</td>
                <td>{{ item['可派车'] ? '是' : '否' }}</td>
                <td>{{ item['结论'] }}</td>
              </tr>
            </tbody>
          </table>
        </template>
      </div>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  listEntries,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import { fetchJson } from '@/api/client'
import type { DetailRow, EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const detailRow = ref<DetailRow | null>(null)
const pendingAction = ref<{ action: string; row: EntryRow } | null>(null)
const actionValues = ref<Record<string, string>>({})
const actionFields = computed(() => {
  if (!pendingAction.value) return []
  return pendingAction.value.action === '缩范围' ? ['派车路段'] : []
})
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  if (action === '缩范围') {
    pendingAction.value = { action, row }
    actionValues.value = { 派车路段: '' }
    return
  }
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    if (detailRow.value && Number(detailRow.value.id) === Number(row.id)) {
      await openDetail(row)
    }
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function submitActionValues() {
  if (!pendingAction.value) return
  const { action, row } = pendingAction.value
  try {
    const result = await applyAction(meta.key, Number(row.id), action, actionValues.value)
    if (!result.ok) throw new Error(result.message)
    pendingAction.value = null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function openDetail(row: EntryRow) {
  errorMessage.value = ''
  try {
    const payload = await fetchJson<DetailRow>(`/api/${meta.key}/${row.id}`)
    detailRow.value = payload
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '详情读取失败'
  }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
