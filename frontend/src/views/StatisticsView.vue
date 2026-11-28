<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import axios from 'axios'
import type { EChartsOption } from 'echarts'
import StatisticsChart from '@/components/StatisticsChart.vue'
import { http, errorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'

interface Distribution {
  name: string
  count: number
}

interface StatisticsResponse {
  mode: 'chainmaker' | 'mock'
  contract: string
  chain_id: string
  generated_at: string
  data: {
    summary: {
      total: number
      valid: number
      revoked: number
      unknown_status: number
      schools: number
      invalid_issue_dates: number
    }
    monthly_issues: { month: string; count: number }[]
    education: Distribution[]
    schools: Distribution[]
  }
}

const auth = useAuthStore()
const result = ref<StatisticsResponse | null>(null)
const loading = ref(false)
const error = ref('')
let active = true
let controller: AbortController | undefined

async function refresh() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  result.value = null
  try {
    await auth.refresh()
    if (!active) return
    if (!auth.user) {
      error.value = '请先到业务工作台登录教育主管部门账号。'
      return
    }
    if (!auth.can('certificate:list')) {
      error.value = '当前账号没有查看全量证书统计的权限。'
      return
    }
    controller = new AbortController()
    const { data } = await http.get<StatisticsResponse>('/certificates/statistics', {
      timeout: 90000, signal: controller.signal,
    })
    if (active) result.value = data
  } catch (failure) {
    if (!active) return
    error.value = errorMessage(failure)
    if (axios.isAxiosError(failure) && failure.response?.status === 401) auth.user = null
  } finally {
    if (active) loading.value = false
  }
}

const cards = computed(() => {
  const summary = result.value?.data.summary
  return summary ? [
    { label: '证书总量', count: summary.total, note: '含已撤销证书' },
    { label: '有效证书', count: summary.valid, note: '当前状态为有效' },
    { label: '已撤销证书', count: summary.revoked, note: '保留链上记录' },
    { label: '院校数量', count: summary.schools, note: '按非空院校名称去重' },
  ] : []
})

const updatedAt = computed(() => result.value
  ? new Date(result.value.generated_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
  : '')

const trendOption = computed<EChartsOption>(() => ({
  color: ['#4b89dc'],
  tooltip: { trigger: 'axis', renderMode: 'richText' },
  grid: { left: 16, right: 24, top: 24, bottom: 16, containLabel: true },
  xAxis: { type: 'category', boundaryGap: false, data: result.value?.data.monthly_issues.map((row) => row.month) ?? [] },
  yAxis: { type: 'value', minInterval: 1 },
  series: [{ name: '颁发数量', type: 'line', smooth: false, symbolSize: 7,
    data: result.value?.data.monthly_issues.map((row) => row.count) ?? [],
  }],
}))

function educationOption(rows: Distribution[]): EChartsOption {
  return {
    color: ['#4b89dc', '#38a18c', '#d3a342', '#8f78c9', '#d47764', '#59a8ba'],
    tooltip: { trigger: 'item', renderMode: 'richText', formatter: '{b}\n{c} 份（{d}%）' },
    legend: { type: 'scroll', bottom: 0, left: 'center', selectedMode: false,
      textStyle: { width: 120, overflow: 'truncate' },
    },
    series: [{ name: '学历分布', type: 'pie', radius: '64%', center: ['50%', '43%'],
      stillShowZeroSum: false,
      label: { position: 'inside', formatter: '{d}%', color: '#fff', fontSize: 13 },
      labelLayout: { hideOverlap: true },
      data: rows.map((row) => ({ name: row.name, value: row.count })),
    }],
  }
}

function distributionOption(rows: Distribution[], color: string): EChartsOption {
  const displayed = rows.slice(0, 10)
  return {
    color: [color],
    tooltip: { trigger: 'axis', renderMode: 'richText', axisPointer: { type: 'shadow' } },
    grid: { left: 8, right: 36, top: 16, bottom: 16, containLabel: true },
    xAxis: { type: 'value', minInterval: 1 },
    yAxis: { type: 'category', inverse: true, data: displayed.map((row) => row.name),
      axisLabel: { width: 100, overflow: 'truncate' },
    },
    series: [{ name: '证书数量', type: 'bar', barMaxWidth: 26,
      label: { show: true, position: 'right' }, data: displayed.map((row) => row.count),
    }],
  }
}

const distributions = computed(() => [
  { title: '学历分布', column: '学历', chart: 'pie', rows: result.value?.data.education ?? [], color: '#4b89dc' },
  { title: '院校分布', column: '院校', chart: 'bar', rows: result.value?.data.schools ?? [], color: '#38a18c' },
])

onMounted(refresh)
onBeforeUnmount(() => {
  active = false
  controller?.abort()
})
</script>

<template>
  <section class="statistics" :aria-busy="loading">
    <div class="page-heading">
      <div><h1>证书统计</h1><p class="muted">查看全量证书的数量、状态与分布。</p></div>
      <div class="page-actions">
        <RouterLink to="/workspace">返回工作台</RouterLink>
        <button type="button" :disabled="loading" @click="refresh">{{ loading ? '正在读取…' : '刷新统计' }}</button>
      </div>
    </div>
    <p v-if="loading" class="notice" role="status">正在读取证书台账，请稍候。</p>
    <p v-if="error" class="notice error" role="alert">{{ error }}</p>

    <template v-if="result">
      <div class="source-line muted">
        <span v-if="result.mode === 'chainmaker'">数据来源：长安链 {{ result.chain_id }} / {{ result.contract }}</span>
        <span v-else>数据来源：模拟数据库</span>
        <span>读取时间：{{ updatedAt }}（北京时间）</span>
      </div>
      <div class="summary-grid">
        <article v-for="card in cards" :key="card.label" class="panel summary-card">
          <h2>{{ card.label }}</h2><strong>{{ card.count.toLocaleString('zh-CN') }}</strong><p class="muted">{{ card.note }}</p>
        </article>
      </div>
      <p class="scope-note muted">统计按证书编号去重，包含 TEST 测试记录。院校名称按填写值统计，不自动合并简称或别名。刷新可重新读取台账。</p>
      <p v-if="result.data.summary.unknown_status" class="notice" role="status">有 {{ result.data.summary.unknown_status }} 份证书状态无法识别，未归入有效或已撤销数量。</p>
      <p v-if="result.data.summary.invalid_issue_dates" class="notice" role="status">有 {{ result.data.summary.invalid_issue_dates }} 份证书颁发日期无效，未计入趋势图，仍计入总量和分布。</p>
      <p v-if="!result.data.summary.total" class="panel empty">暂无证书记录。颁发证书后可刷新查看统计。</p>

      <template v-else>
        <section class="panel trend">
          <h2>近 12 个月颁发数量</h2>
          <p class="muted">含本月，按证书填写的颁发日期汇总，包含后续已撤销的证书；不代表交易上链时间。</p>
          <StatisticsChart :option="trendOption" label="近十二个月颁发数量折线图，具体数量见下方数据表" />
          <details><summary>查看月度数据</summary>
            <table><caption class="sr-only">近十二个月颁发数量</caption><thead><tr><th scope="col">月份</th><th scope="col">证书数量</th></tr></thead>
              <tbody><tr v-for="row in result.data.monthly_issues" :key="row.month"><th scope="row">{{ row.month }}</th><td>{{ row.count }}</td></tr></tbody>
            </table>
          </details>
        </section>
        <div class="distribution-grid">
          <section v-for="group in distributions" :key="group.title" class="panel distribution">
            <h2>{{ group.title }}</h2>
            <p class="muted">{{ group.chart === 'pie' ? '显示各学历占全部证书的比例，含已撤销记录。' : '统计全部证书，含已撤销记录。图中最多显示数量前 10 项。' }}</p>
            <StatisticsChart :option="group.chart === 'pie' ? educationOption(group.rows) : distributionOption(group.rows, group.color)"
              :label="`${group.title}${group.chart === 'pie' ? '扇形图' : '柱状图'}，完整数量见下方数据表`" />
            <details><summary>查看全部数据（{{ group.rows.length }} 项）</summary>
              <div class="table-scroll"><table><caption class="sr-only">{{ group.title }}</caption>
                <thead><tr><th scope="col">{{ group.column }}</th><th scope="col">证书数量</th><th v-if="group.chart === 'pie'" scope="col">占比</th></tr></thead>
                <tbody><tr v-for="row in group.rows" :key="row.name"><th scope="row">{{ row.name }}</th><td>{{ row.count }}</td><td v-if="group.chart === 'pie'">{{ (row.count / result.data.summary.total * 100).toFixed(1) }}%</td></tr></tbody>
              </table></div>
            </details>
          </section>
        </div>
      </template>
    </template>
  </section>
</template>

<style scoped>
.statistics { max-width: 1200px; margin: auto; }
.page-heading, .page-actions, .source-line { display: flex; align-items: center; flex-wrap: wrap; gap: 16px; }
.page-heading { justify-content: space-between; margin-bottom: 24px; }
.page-heading h1 { font-size: 30px; }
.page-heading p { margin-top: 8px; }
.page-actions a { color: var(--accent); }
button { padding: 10px 18px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); color: var(--accent); cursor: pointer; }
button:hover { border-color: var(--accent); }
button:disabled { opacity: .6; cursor: wait; }
.muted { color: var(--muted); font-size: 14px; }
.source-line { justify-content: space-between; margin-bottom: 16px; }
.summary-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; }
.panel { padding: 24px; border: 1px solid var(--border); border-radius: 14px; background: var(--surface); min-width: 0; }
h2 { font-size: 19px; margin-bottom: 8px; }
.summary-card h2 { font-size: 15px; font-weight: 500; }
.summary-card strong { display: block; font-size: 34px; font-variant-numeric: tabular-nums; margin: 8px 0; }
.scope-note { margin: 16px 0 24px; }
.notice { padding: 14px 18px; margin: 16px 0; border-left: 3px solid var(--accent); background: var(--accent-soft); }
.error { border-color: #d04a4a; }
.distribution-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; margin-top: 20px; }
.empty { text-align: center; padding: 48px 24px; }
summary { cursor: pointer; color: var(--accent); padding: 8px 0; }
table { width: 100%; border-collapse: collapse; font-size: 14px; margin-top: 12px; }
th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--border); overflow-wrap: anywhere; }
th { font-weight: 500; }
td { width: 100px; font-variant-numeric: tabular-nums; }
.table-scroll { max-height: 360px; overflow: auto; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
@media (max-width: 900px) { .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } .distribution-grid { grid-template-columns: 1fr; } }
@media (max-width: 480px) { .panel { padding: 16px; } .summary-grid { gap: 10px; } .summary-card strong { font-size: 28px; } .page-heading h1 { font-size: 26px; } }
</style>
