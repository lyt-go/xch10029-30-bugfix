<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>地质灾害风险仪表板</h2>
        <p class="page-desc">跨模块风险聚合视图：隐患点、设备、预警、搬迁等关键指标统一监控。</p>
      </div>
    </header>

    <p v-if="state === 'error'" role="alert">风险数据暂时无法读取。 <button class="btn" @click="reload">重试</button></p>
    <p v-else-if="state === 'loading'" role="status">正在加载风险数据…</p>

    <template v-if="state === 'ready'">
      <!-- 风险分布卡片 -->
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">高/极高风险隐患点</span>
          <strong class="stat-value">{{ data.high_risk_count }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">活跃预警</span>
          <strong class="stat-value">{{ data.active_warnings }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">异常设备</span>
          <strong class="stat-value">{{ data.abnormal_devices }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">加速变形/临滑数据</span>
          <strong class="stat-value" data-testid="critical-displacement">{{ data.critical_displacement }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">已纠正为正常范围</span>
          <strong class="stat-value" data-testid="normalized-displacement">{{ data.normalized_displacement }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">暴雨站点</span>
          <strong class="stat-value">{{ data.heavy_rain_stations }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">紧急检查</span>
          <strong class="stat-value">{{ data.urgent_inspects }}</strong>
        </article>
      </div>

      <!-- 风险等级分布 -->
      <h3 style="margin-top: 24px;">隐患点风险等级分布</h3>
      <div class="stat-row">
        <article v-for="(count, level) in data.risk_distribution" :key="level" class="stat-card">
          <span class="stat-label">{{ level }} 风险</span>
          <strong class="stat-value">{{ count }}</strong>
        </article>
      </div>

      <!-- 预警等级分布 -->
      <h3 style="margin-top: 24px;">当前活跃预警等级分布</h3>
      <p v-if="!Object.keys(data.warning_levels).length" style="color: var(--gray);">暂无活跃预警</p>
      <div v-else class="stat-row">
        <article v-for="(count, level) in data.warning_levels" :key="level" class="stat-card">
          <span class="stat-label">{{ level }} 预警</span>
          <strong class="stat-value">{{ count }}</strong>
        </article>
      </div>

      <!-- 高/极高风险隐患点详情 -->
      <h3 style="margin-top: 24px;">高/极高风险隐患点</h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>编号</th><th>灾害类型</th><th>地理位置</th><th>风险等级</th><th>当前状态</th></tr>
        </thead>
        <tbody>
          <tr v-for="hp in data.high_risk_details" :key="String(hp.id)">
            <td>{{ hp['隐患点编号'] }}</td>
            <td>{{ hp['灾害类型'] }}</td>
            <td>{{ hp['地理位置'] }}</td>
            <td><strong :style="{ color: hp['风险等级'] === '极高' ? 'red' : 'orange' }">{{ hp['风险等级'] }}</strong></td>
            <td>{{ hp['status'] }}</td>
          </tr>
        </tbody>
      </table></div>

      <!-- 活跃预警详情 -->
      <h3 style="margin-top: 24px;">活跃预警详情</h3>
      <div v-if="data.active_warning_details.length" class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>预警编号</th><th>隐患点</th><th>预警等级</th><th>影响范围</th><th>发布时间</th></tr>
        </thead>
        <tbody>
          <tr v-for="w in data.active_warning_details" :key="w.id">
            <td>{{ w['预警编号'] }}</td>
            <td>{{ w['隐患点'] }}</td>
            <td><strong :style="{ color: w['预警等级'] === '红色' ? 'red' : 'orange' }">{{ w['预警等级'] }}</strong></td>
            <td>{{ w['影响范围'] }}</td>
            <td>{{ w['发布时间'] }}</td>
          </tr>
        </tbody>
      </table></div>
      <p v-else style="color: var(--gray);">暂无活跃预警</p>
      <!-- 位移纠正核对单 -->
      <h3 style="margin-top: 24px;">位移纠正核对单</h3>
      <div v-if="data.correction_checklists.length" class="table-scroll"><table class="data-table" data-testid="correction-checklists">
        <thead>
          <tr><th>纠正单号</th><th>关联位移编号</th><th>关联预警</th><th>原状态</th><th>纠正后状态</th><th>纠正时间</th><th>影响路段</th><th>状态</th></tr>
        </thead>
        <tbody>
          <tr v-for="item in data.correction_checklists" :key="String(item['纠正单号'])">
            <td>{{ item['纠正单号'] }}</td>
            <td>{{ item['关联位移编号'] }}</td>
            <td>{{ item['关联预警'] }}</td>
            <td>{{ item['原位移状态'] }}</td>
            <td>{{ item['纠正后状态'] }}</td>
            <td>{{ item['纠正时间'] }}</td>
            <td>{{ item['影响路段'] }}</td>
            <td>{{ item['status'] }}</td>
          </tr>
        </tbody>
      </table></div>
      <p v-else style="color: var(--gray);">暂无位移纠正记录</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { fetchJson } from '@/api/client'

type DetailRow = { id: number; [key: string]: string | number | boolean | null }
interface RiskDashboard {
  risk_distribution: Record<string, number>
  high_risk_count: number
  active_monitor_count: number
  active_warnings: number
  warning_levels: Record<string, number>
  abnormal_devices: number
  critical_displacement: number
  normalized_displacement: number
  heavy_rain_stations: number
  active_relocate: number
  urgent_inspects: number
  active_abnormal_duty: number
  high_risk_details: DetailRow[]
  active_warning_details: DetailRow[]
  critical_displacement_details: DetailRow[]
  corrected_displacement_details: DetailRow[]
  correction_checklists: DetailRow[]
  urgent_inspect_details: DetailRow[]
}

const data = ref<RiskDashboard>({
  risk_distribution: {},
  high_risk_count: 0,
  active_monitor_count: 0,
  active_warnings: 0,
  warning_levels: {},
  abnormal_devices: 0,
  critical_displacement: 0,
  normalized_displacement: 0,
  heavy_rain_stations: 0,
  active_relocate: 0,
  urgent_inspects: 0,
  active_abnormal_duty: 0,
  high_risk_details: [],
  active_warning_details: [],
  critical_displacement_details: [],
  corrected_displacement_details: [],
  correction_checklists: [],
  urgent_inspect_details: [],
})

const state = ref<'loading' | 'ready' | 'error'>('loading')
async function reload() {
  state.value = 'loading'
  try {
    const payload = await fetchJson<RiskDashboard>('/api/dashboard/risk')
    data.value = payload
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
}
onMounted(reload)
</script>