<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import axios from 'axios'
import { http, errorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import type { Certificate } from '@/types/certificate'
import { exportCertificatePdf } from '@/utils/certificatePdf'
import IntegrityPanel from '@/components/IntegrityPanel.vue'

interface QueryResponse {
  mode: 'chainmaker' | 'mock'
  data: Certificate[]
}

const route = useRoute()
const auth = useAuthStore()
const certificate = ref<Certificate | null>(null)
const paper = ref<HTMLElement | null>(null)
const mode = ref('')
const readAt = ref('')
const loading = ref(false)
const exporting = ref(false)
const loggingIn = ref(false)
const sessionReady = ref(false)
const error = ref('')
const username = ref('')
const password = ref('')
let active = true
let revision = 0
let controller: AbortController | undefined
let exportController: AbortController | undefined

const certId = computed(() => String(route.params.certId ?? ''))
const rawJson = computed(() => JSON.stringify(certificate.value, null, 2))
const statusText = computed(() => {
  if (certificate.value?.status === 'valid') return '有效'
  if (certificate.value?.status === 'revoked') return '已撤销'
  return '未知状态'
})

function displayDate(value: string) {
  return /^\d{8}$/.test(value) ? `${value.slice(0, 4)}-${value.slice(4, 6)}-${value.slice(6, 8)}` : value
}

const fields = computed(() => certificate.value ? [
  { label: '姓名', value: certificate.value.name },
  { label: '学生 ID', value: certificate.value.student_id },
  { label: '学历', value: certificate.value.eduction },
  { label: '院校', value: certificate.value.school_name },
  { label: '专业', value: certificate.value.major },
  { label: '毕业日期', value: displayDate(certificate.value.graduation_date) },
  { label: '颁发日期', value: displayDate(certificate.value.issue_date) },
] : [])

async function refresh() {
  const requestRevision = ++revision
  const requestedId = certId.value
  controller?.abort()
  const requestController = new AbortController()
  controller = requestController
  loading.value = true
  error.value = ''
  certificate.value = null
  try {
    await auth.refresh()
    if (!active || requestRevision !== revision) return false
    sessionReady.value = true
    if (!auth.user) return false
    if (!auth.can('certificate:query')) throw new Error('当前账号没有证书查询权限。')
    const { data } = await http.get<QueryResponse>('/certificates/query', {
      params: { cert_id: requestedId }, signal: requestController.signal, timeout: 90000,
    })
    if (!active || requestRevision !== revision) return false
    const found = data.data.find((item) => item.cert_id === requestedId)
    if (!found) throw new Error('未找到该证书。')
    if (!['chainmaker', 'mock'].includes(data.mode)) throw new Error('无法识别证书数据来源。')
    certificate.value = found
    mode.value = data.mode
    readAt.value = new Date().toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
    return true
  } catch (failure) {
    if (active && requestRevision === revision) {
      error.value = errorMessage(failure)
      if (axios.isAxiosError(failure) && failure.response?.status === 401) auth.user = null
    }
    return false
  } finally {
    if (active && requestRevision === revision) loading.value = false
  }
}

async function login() {
  if (loggingIn.value) return
  loggingIn.value = true
  error.value = ''
  try {
    await auth.login(username.value, password.value)
    password.value = ''
    if (active) await refresh()
  } catch (failure) {
    if (active) error.value = errorMessage(failure)
  } finally {
    loggingIn.value = false
  }
}

function clearExpiredSession() {
  auth.user = null
  certificate.value = null
}

async function output(kind: 'pdf' | 'print') {
  if (exporting.value || loading.value) return
  exporting.value = true
  const requestedId = certId.value
  const operation = new AbortController()
  exportController = operation
  try {
    if (!await refresh()) return
    await nextTick()
    await document.fonts.ready
    if (!active || operation.signal.aborted || requestedId !== certId.value || !paper.value) return
    if (kind === 'print') {
      window.print()
    } else {
      const safeId = requestedId.replace(/[^A-Za-z0-9._-]/g, '_')
      await exportCertificatePdf(paper.value, `certificate_${safeId}_${certificate.value?.status}.pdf`, operation.signal)
    }
  } catch (failure) {
    if (active && !operation.signal.aborted) error.value = errorMessage(failure)
  } finally {
    if (active) exporting.value = false
  }
}

watch(certId, () => {
  exportController?.abort()
  void refresh()
}, { immediate: true })

onMounted(() => document.body.classList.add('certificate-detail-route'))
onBeforeUnmount(() => {
  active = false
  controller?.abort()
  exportController?.abort()
  document.body.classList.remove('certificate-detail-route')
})
</script>

<template>
  <section class="certificate-detail" :aria-busy="loading || exporting">
    <div class="detail-toolbar screen-only">
      <div><h1>证书详情</h1><RouterLink to="/workspace">返回业务工作台</RouterLink></div>
      <div class="detail-actions">
        <button type="button" :disabled="loading || exporting || loggingIn" @click="refresh">刷新记录</button>
        <button v-if="certificate" type="button" :disabled="loading || exporting" @click="output('pdf')">导出 PDF</button>
        <button v-if="certificate" type="button" :disabled="loading || exporting" @click="output('print')">打印</button>
      </div>
    </div>
    <p v-if="error" class="feedback error screen-only" role="alert">{{ error }}</p>
    <p v-if="loading || exporting" class="feedback screen-only" role="status">{{ loading ? '正在读取证书记录…' : '正在准备证书文件…' }}</p>
    <form v-if="sessionReady && !auth.user" class="login-panel screen-only" @submit.prevent="login">
      <h2>登录后查看证书</h2>
      <p>使用已有的查询机构、高校或教育主管部门账号。</p>
      <label>用户名<input v-model="username" autocomplete="username" required maxlength="64" /></label>
      <label>密码<input v-model="password" type="password" autocomplete="current-password" required /></label>
      <button :disabled="loggingIn || loading">{{ loggingIn ? '正在登录…' : '登录并查看' }}</button>
    </form>

    <template v-if="certificate">
      <p class="output-note screen-only">导出和打印前会重新读取记录。文件保留读取时的状态，后续状态变更请在系统中查询。</p>
      <article ref="paper" class="certificate-sheet">
        <header class="sheet-heading" data-export-block>
          <p class="sheet-source">{{ mode === 'chainmaker' ? '学历证书存证记录' : '模拟证书记录' }}</p>
          <h2>学历证书信息</h2>
          <span class="status-label" :class="{ revoked: certificate.status === 'revoked', unknown: !['valid', 'revoked'].includes(certificate.status) }">状态：{{ statusText }}</span>
        </header>
        <p class="certificate-number" data-export-block>证书编号：{{ certificate.cert_id }}</p>
        <table class="certificate-fields">
          <tbody><tr v-for="field in fields" :key="field.label" data-export-block><th scope="row">{{ field.label }}</th><td>{{ field.value || '未填写' }}</td></tr></tbody>
        </table>
        <div v-if="certificate.status === 'revoked'" class="revocation" data-export-block>
          <h3>撤销记录</h3><p>{{ certificate.revoke_reason || '未填写撤销原因' }}</p>
        </div>
        <div class="record-details">
          <div data-export-block><h3>颁发交易编号</h3><p>{{ certificate.tx_id || '未记录' }}</p></div>
          <div v-if="certificate.revoke_tx_id" data-export-block><h3>撤销交易编号</h3><p>{{ certificate.revoke_tx_id }}</p></div>
          <div data-export-block><h3>内容哈希</h3><p>{{ certificate.hash || '未记录' }}</p></div>
          <div v-if="certificate.issuer_org" data-export-block><h3>链上颁发组织</h3><p>{{ certificate.issuer_org }}</p></div>
        </div>
        <footer class="sheet-footer" data-export-block>
          <p>数据来源：{{ mode === 'chainmaker' ? '长安链' : '模拟数据库' }}</p>
          <p>记录读取时间：{{ readAt }}（北京时间）</p>
        </footer>
      </article>
      <details class="raw-data screen-only"><summary>查看原始数据 JSON</summary><pre>{{ rawJson }}</pre></details>
      <IntegrityPanel v-if="mode === 'chainmaker'" class="screen-only" :certificate="certificate" @unauthorized="clearExpiredSession" />
    </template>
  </section>
</template>

<style scoped>
.certificate-detail { max-width: 1000px; margin: auto; }
.detail-toolbar, .detail-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; }
.detail-toolbar { justify-content: space-between; margin-bottom: 24px; }
.detail-toolbar a { display: inline-block; margin-top: 8px; color: var(--accent); }
button { padding: 10px 18px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); color: var(--accent); cursor: pointer; }
button:hover { border-color: var(--accent); }
button:disabled { opacity: .6; cursor: wait; }
.feedback { margin: 16px 0; padding: 12px 16px; background: var(--accent-soft); }
.error { border-left: 3px solid #b43a3a; }
.login-panel { max-width: 440px; padding: 24px; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; }
.login-panel p, .output-note { font-size: 14px; color: var(--muted); }
.output-note { margin-bottom: 20px; }
label { display: block; margin: 16px 0; }
input { display: block; width: 100%; margin-top: 8px; padding: 10px 12px; font: inherit; color: var(--text); background: var(--page-bg); border: 1px solid var(--border); border-radius: 8px; }
.certificate-sheet { max-width: 794px; margin: auto; padding: 40px; color: #223249; background: #fff; border: 1px solid #b6c4d6; border-top: 5px solid #345e8e; color-scheme: light; overflow-wrap: anywhere; }
.sheet-heading { text-align: center; padding-bottom: 22px; border-bottom: 1px solid #dce3ec; }
.sheet-source { color: #617085; font-size: 13px; }
.sheet-heading h2 { font-size: 28px; margin: 10px 0 16px; letter-spacing: .12em; }
.status-label { display: inline-block; padding: 3px 14px; border: 1px solid #8bb3a1; color: #246447; border-radius: 4px; font-size: 14px; }
.status-label.revoked { color: #a22e2e; border-color: #c48080; }
.status-label.unknown { color: #805b15; border-color: #bca15a; }
.certificate-number { font-size: 13px; margin: 20px 0 12px; word-break: break-all; }
.certificate-fields { width: 100%; border-collapse: collapse; table-layout: fixed; }
.certificate-fields th, .certificate-fields td { padding: 11px 4px; text-align: left; border-bottom: 1px solid #e4e9f0; vertical-align: top; word-break: break-word; }
.certificate-fields th { width: 110px; color: #617085; font-weight: 400; }
.revocation { margin-top: 20px; padding: 12px 16px; border: 1px solid #c48080; color: #922c2c; }
.revocation h3 { font-size: 15px; margin-bottom: 6px; }
.revocation p { white-space: pre-wrap; word-break: break-word; }
.record-details { margin-top: 24px; font-size: 12px; }
.record-details > div { padding-bottom: 12px; }
.record-details h3 { color: #617085; font-size: 12px; font-weight: 400; }
.record-details p { word-break: break-all; }
.sheet-footer { margin-top: 8px; padding-top: 16px; border-top: 1px solid #dce3ec; color: #617085; font-size: 12px; }
.raw-data { margin-top: 24px; padding: 20px; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; }
summary { cursor: pointer; color: var(--accent); }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px; }
@media (max-width: 600px) { .certificate-sheet { padding: 20px; } .sheet-heading h2 { font-size: 24px; } .certificate-fields th { width: 84px; } }
</style>

<style>
@media print {
  @page { size: A4 portrait; margin: 12mm; }
  body.certificate-detail-route { min-width: 0; background: #fff; color: #223249; }
  body.certificate-detail-route .site-header,
  body.certificate-detail-route .site-footer,
  body.certificate-detail-route .skip-link,
  body.certificate-detail-route .screen-only { display: none !important; }
  body.certificate-detail-route .app-shell { display: block; min-height: 0; }
  body.certificate-detail-route .page-content { width: 100%; margin: 0; }
  body.certificate-detail-route .certificate-sheet { width: 100%; max-width: none; margin: 0; padding: 8mm; print-color-adjust: exact; -webkit-print-color-adjust: exact; }
  body.certificate-detail-route [data-export-block] { break-inside: avoid; }
}
</style>
