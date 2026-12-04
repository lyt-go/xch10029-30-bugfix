<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>派车核定</h2>
        <p class="page-desc">同一预警只有一个可派班组名额：撤回的位移范围不授权派车，未证实的路段不能冒用其他来源的覆盖。</p>
      </div>
      <button class="btn" type="button" data-testid="reload-dispatch" @click="reload">刷新</button>
    </header>

    <p v-if="state === 'error'" role="alert">派车核定暂时无法读取。 <button class="btn" @click="reload">重试</button></p>
    <p v-else-if="state === 'loading'" role="status">正在核定派车…</p>

    <template v-if="state === 'ready'">
      <article v-for="item in data.warnings" :key="item['预警编号']" class="evidence-card" :data-testid="`adjudication-${item['预警编号']}`">
        <header class="page-head" style="margin-top: 0;">
          <div>
            <h3>{{ item['预警编号'] }} 派车核定</h3>
            <p class="page-desc">{{ item['派车核定']['结论'] }}</p>
          </div>
        </header>

        <p class="status-legend">
          <span class="legend-item">有效路段：{{ (item['有效路段'] || []).join('、') || '无' }}</span>
          <span class="legend-item">撤回路段：{{ (item['失效路段'] || []).join('、') || '无' }}</span>
          <span class="legend-item">唯一名额：{{ item['派车核定']['唯一名额'] }}</span>
        </p>

        <div class="table-scroll"><table class="data-table" :data-testid="`acceptances-${item['预警编号']}`">
          <thead>
            <tr><th>受理号</th><th>申请班组</th><th>申请范围</th><th>有效范围</th><th>派车状态</th><th>可派车</th><th>结论</th></tr>
          </thead>
          <tbody>
            <tr v-for="acceptance in item['派车核定']['受理核算']" :key="acceptance['受理号']">
              <td>{{ acceptance['受理号'] }}</td>
              <td>{{ acceptance['申请班组'] }}</td>
              <td>{{ acceptance['申请范围'] }}</td>
              <td>{{ acceptance['有效范围'] }}</td>
              <td>{{ acceptance['派车状态'] }}</td>
              <td>{{ acceptance['可派车'] ? '是' : '否' }}</td>
              <td>{{ acceptance['结论'] }}</td>
            </tr>
          </tbody>
        </table></div>

        <p v-if="item['派车核定']['最终派车']" data-testid="final-dispatch">
          实际派出：{{ item['派车核定']['最终派车']['班组'] }}（{{ item['派车核定']['最终派车']['受理号'] }}），
          路段：{{ item['派车核定']['最终派车']['路段'] }}，
          派工单：{{ item['派车核定']['最终派车']['派工单号'] }}
        </p>
        <p v-else class="page-desc" data-testid="final-dispatch">尚未派出：名额仍在等待唯一一方落地。</p>

        <h4>各方判定</h4>
        <div class="table-scroll"><table class="data-table" :data-testid="`verdicts-${item['预警编号']}`">
          <thead><tr><th>受理号</th><th>班组</th><th>判定</th><th>等待原因</th></tr></thead>
          <tbody>
            <tr v-for="verdict in item['派车核定']['各方判定']" :key="verdict['受理号']">
              <td>{{ verdict['受理号'] }}</td>
              <td>{{ verdict['申请班组'] }}</td>
              <td>{{ verdict['判定'] }}</td>
              <td>{{ verdict['等待原因'] || '—' }}</td>
            </tr>
          </tbody>
        </table></div>

        <h4>原公告采用的依据</h4>
        <div class="table-scroll"><table class="data-table" :data-testid="`original-${item['预警编号']}`">
          <thead><tr><th>来源类型</th><th>来源编号</th><th>监测段落</th><th>说明</th></tr></thead>
          <tbody>
            <tr v-for="(base, index) in item['原发布依据']" :key="index">
              <td>{{ base['来源类型'] }}</td>
              <td>{{ base['来源编号'] }}</td>
              <td>{{ base['监测段落'] }}</td>
              <td>{{ base['说明'] || '—' }}</td>
            </tr>
          </tbody>
        </table></div>
      </article>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { fetchJson } from '@/api/client'

interface AdjudicationWarning {
  预警编号: string
  有效路段: string[]
  失效路段: string[]
  原发布依据: { 来源类型: string; 来源编号: string; 监测段落: string; 说明: string }[]
  派车核定: {
    结论: string
    唯一名额: number
    受理核算: {
      受理号: string
      申请班组: string
      申请范围: string
      有效范围: string
      派车状态: string
      可派车: boolean
      结论: string
    }[]
    最终派车: { 班组: string; 受理号: string; 路段: string; 派工单号: string } | null
    各方判定: { 受理号: string; 申请班组: string; 判定: string; 等待原因: string }[]
  }
}

const data = ref<{ warnings: AdjudicationWarning[] }>({ warnings: [] })
const state = ref<'loading' | 'ready' | 'error'>('loading')

async function reload() {
  state.value = 'loading'
  try {
    data.value = await fetchJson<{ warnings: AdjudicationWarning[] }>('/api/evidence/overview')
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
}
onMounted(reload)
</script>
