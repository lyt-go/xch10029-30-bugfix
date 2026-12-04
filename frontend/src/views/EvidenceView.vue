<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>预警证据复核</h2>
        <p class="page-desc">值班人按位移纠正核对单复核预警：原公告采用的依据、现在仍有效的路段，以及撤回路段。</p>
      </div>
      <button class="btn" type="button" data-testid="reload-evidence" @click="reload">刷新</button>
    </header>

    <p v-if="state === 'error'" role="alert">证据数据暂时无法读取。 <button class="btn" @click="reload">重试</button></p>
    <p v-else-if="state === 'loading'" role="status">正在核算预警证据…</p>

    <template v-if="state === 'ready'">
      <article v-for="warning in data.warnings" :key="warning['预警编号']" class="evidence-card" :data-testid="`warning-${warning['预警编号']}`">
        <header class="page-head" style="margin-top: 0;">
          <div>
            <h3>{{ warning['预警编号'] }}（{{ warning['预警等级'] }}，{{ warning['预警状态'] }}）</h3>
            <p class="page-desc">{{ warning['复核结论'] }}</p>
          </div>
        </header>

        <p class="status-legend">
          <span class="legend-item">有效路段：{{ (warning['有效路段'] || []).join('、') || '无' }}</span>
          <span class="legend-item">撤回路段：{{ (warning['失效路段'] || []).join('、') || '无' }}</span>
          <span class="legend-item">未证实路段：{{ (warning['未证实路段'] || []).join('、') || '无' }}</span>
          <span class="legend-item">需复核：{{ warning['需复核'] ? '是' : '否' }}</span>
        </p>

        <div class="table-scroll"><table class="data-table">
          <thead>
            <tr><th>来源类型</th><th>来源编号</th><th>监测段落</th><th>当前证据状态</th><th>说明</th><th>纠正单号</th><th>纠正时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="(base, index) in warning['依据']" :key="index">
              <td>{{ base['来源类型'] }}</td>
              <td>{{ base['来源编号'] }}</td>
              <td>{{ base['监测段落'] }}</td>
              <td :data-testid="`evidence-state-${warning['预警编号']}-${base['来源编号']}`">{{ base['状态'] }}</td>
              <td>{{ base['依据说明'] }}</td>
              <td>{{ base['纠正单号'] || '—' }}</td>
              <td>{{ base['纠正时间'] || '—' }}</td>
            </tr>
          </tbody>
        </table></div>

        <h4>原公告采用的依据</h4>
        <div class="table-scroll"><table class="data-table">
          <thead><tr><th>来源类型</th><th>来源编号</th><th>监测段落</th><th>说明</th></tr></thead>
          <tbody>
            <tr v-for="(base, index) in warning['原发布依据']" :key="index">
              <td>{{ base['来源类型'] }}</td>
              <td>{{ base['来源编号'] }}</td>
              <td>{{ base['监测段落'] }}</td>
              <td>{{ base['说明'] }}</td>
            </tr>
          </tbody>
        </table></div>

        <h4>位移纠正核对单</h4>
        <div v-if="warning['关联纠正记录'].length" class="table-scroll"><table class="data-table" :data-testid="`corrections-${warning['预警编号']}`">
          <thead><tr><th>纠正单号</th><th>位移编号</th><th>纠正时间</th><th>纠正后状态</th><th>状态</th></tr></thead>
          <tbody>
            <tr v-for="item in warning['关联纠正记录']" :key="item['纠正单号']">
              <td>{{ item['纠正单号'] }}</td>
              <td>{{ item['关联位移编号'] }}</td>
              <td>{{ item['纠正时间'] }}</td>
              <td>{{ item['纠正后状态'] }}</td>
              <td>{{ item['状态'] }}</td>
            </tr>
          </tbody>
        </table></div>
        <p v-else class="page-desc">该预警尚无位移纠正记录。</p>

        <h4>派车核定（唯一名额）</h4>
        <p data-testid="dispatch-conclusion">{{ warning['派车核定']['结论'] }}</p>
      </article>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { fetchJson } from '@/api/client'

type EvidenceRecord = {
  预警编号: string
  预警等级: string
  预警状态: string
  复核结论: string
  有效路段: string[]
  失效路段: string[]
  未证实路段: string[]
  需复核: boolean
  依据: { 来源类型: string; 来源编号: string; 监测段落: string; 状态: string; 依据说明: string; 纠正单号: string; 纠正时间: string }[]
  原发布依据: { 来源类型: string; 来源编号: string; 监测段落: string; 说明: string }[]
  关联纠正记录: { 纠正单号: string; 关联位移编号: string; 纠正时间: string; 纠正后状态: string; 状态: string }[]
  派车核定: { 结论: string; 受理核算: { 受理号: string; 申请班组: string; 结论: string }[]; 最终派车: { 班组: string; 受理号: string; 路段: string; 派工单号: string } | null }
}

interface EvidenceOverview {
  warnings: EvidenceRecord[]
}

const data = ref<EvidenceOverview>({ warnings: [] })
const state = ref<'loading' | 'ready' | 'error'>('loading')

async function reload() {
  state.value = 'loading'
  try {
    data.value = await fetchJson<EvidenceOverview>('/api/evidence/overview')
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
}
onMounted(reload)
</script>
