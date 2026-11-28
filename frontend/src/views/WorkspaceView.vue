<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import axios from 'axios'
import { http, errorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import type { Certificate } from '@/types/certificate'
import CertificateLedger from '@/components/CertificateLedger.vue'

const auth = useAuthStore()
const busy = ref(false)
const ready = ref(false)
const error = ref('')
const message = ref('')
const mode = ref('')
const writePending = ref(false)
const pendingInfo = ref('')
const tab = ref('query')
const username = ref('')
const password = ref('')
const queryType = ref('cert')
const query = reactive({ cert_id: '', student_id: '', name: '' })
const revokeForm = reactive({ cert_id: '', revoke_reason: '' })
const form = reactive({ student_id: '', name: '', eduction: '', school_name: '', major: '', issue_date: '', graduation_date: '' })
const rows = ref<Certificate[]>([])
const reasons = reactive<Record<string, string>>({})

function clearForms() {
  Object.assign(query, { cert_id: '', student_id: '', name: '' })
  Object.assign(revokeForm, { cert_id: '', revoke_reason: '' })
  for (const key of Object.keys(form) as (keyof typeof form)[]) form[key] = ''
  for (const key of Object.keys(reasons)) delete reasons[key]
}

function statusLabel(status: string) {
  return status === 'valid' ? '有效' : status === 'revoked' ? '已撤销' : '未知状态'
}

async function perform(action: () => Promise<void>, write = false) {
  if (busy.value) return
  busy.value = true
  auth.businessBusy = true
  error.value = ''
  message.value = ''
  try {
    await action()
  } catch (failure) {
    error.value = errorMessage(failure)
    if (write && axios.isAxiosError(failure) && (!failure.response || failure.response.data?.error?.code === 'CHAIN_PENDING')) {
      writePending.value = true
      const response = failure.response?.data
      pendingInfo.value = ['交易结果待确认，请勿重复颁发或撤销。', response?.tx_id ? `交易编号：${response.tx_id}` : '', response?.cert_id ? `证书编号：${response.cert_id}` : ''].filter(Boolean).join(' ')
    }
    if (axios.isAxiosError(failure) && failure.response?.status === 401) {
      auth.user = null
      rows.value = []
      clearForms()
    }
  } finally {
    busy.value = false
    auth.businessBusy = false
  }
}

async function initialize() {
  await perform(async () => {
    ready.value = false
    const { data } = await http.get('/system')
    mode.value = data.mode
    if (!['mock', 'chainmaker'].includes(mode.value)) throw new Error('后端返回了未知运行模式。')
    await auth.refresh()
    ready.value = true
  })
}

function login() {
  void perform(async () => {
    await auth.login(username.value, password.value)
    password.value = ''
    tab.value = 'query'
    rows.value = []
    clearForms()
  })
}

function search() {
  void perform(async () => {
    rows.value = []
    const params = queryType.value === 'cert' ? { cert_id: query.cert_id } : { student_id: query.student_id, name: query.name }
    const { data } = await http.get('/certificates/query', { params, timeout: 90000 })
    rows.value = data.data
    if (!rows.value.length) message.value = '未找到对应的证书。'
  })
}

function issue() {
  if (writePending.value) return
  void perform(async () => {
    if (form.graduation_date > form.issue_date) throw new Error('毕业日期不能晚于颁发日期。')
    rows.value = []
    const { data } = await http.post('/certificates', {
      ...form,
      issue_date: form.issue_date.replace(/-/g, ''),
      graduation_date: form.graduation_date.replace(/-/g, ''),
    }, { headers: { 'X-CSRF-Token': auth.token }, timeout: 170000 })
    rows.value = [data.data]
    message.value = mode.value === 'mock' ? '模拟颁发成功。请保存证书编号。' : '证书已上链。请保存证书编号。'
    for (const key of Object.keys(form) as (keyof typeof form)[]) form[key] = ''
  }, true)
}

function listAll() {
  void perform(async () => {
    rows.value = []
    const { data } = await http.get('/certificates', { timeout: 90000 })
    rows.value = data.data
    if (!rows.value.length) message.value = '暂无证书记录。'
  })
}

function revoke(certId: string, reason: string, direct = false) {
  if (writePending.value) return
  void perform(async () => {
    if (direct) rows.value = []
    const { data } = await http.post(`/certificates/${encodeURIComponent(certId)}/revoke`, {
      revoke_reason: reason,
    }, { headers: { 'X-CSRF-Token': auth.token }, timeout: 170000 })
    rows.value = direct ? [data.data] : rows.value.map((row) => row.cert_id === certId ? data.data : row)
    if (direct) Object.assign(revokeForm, { cert_id: '', revoke_reason: '' })
    delete reasons[certId]
    message.value = mode.value === 'mock' ? '模拟证书已撤销。' : '链上证书已撤销。'
  }, true)
}

function prepareRevoke(certificate: Certificate) {
  selectTab('revoke')
  revokeForm.cert_id = certificate.cert_id
  revokeForm.revoke_reason = ''
}

function selectTab(value: string) {
  tab.value = value
  rows.value = []
  error.value = ''
  message.value = ''
}

onMounted(initialize)
</script>

<template>
  <section class="workspace" :class="{ 'ledger-workspace': tab === 'list' }">
    <h1>业务工作台</h1>
    <p v-if="mode === 'mock'" class="simulation">模拟链模式 · 数据保存在测试数据库，不产生真实链上交易。</p>
    <p v-else-if="mode === 'chainmaker'" class="simulation">长安链 · chain1 / cc71 · 颁发和撤销将提交真实交易。</p>
    <p v-if="pendingInfo" class="feedback pending" role="alert">{{ pendingInfo }} 请先核查链上结果，确认后再刷新页面继续操作。</p>
    <p v-if="error" class="feedback error" role="alert">{{ error }}</p>
    <p v-if="message" class="feedback" role="status">{{ message }}</p>
    <p v-if="busy" role="status">正在处理…</p>
    <button v-if="!ready && !busy" type="button" @click="initialize">重新连接服务</button>

    <form v-if="ready && !auth.user" class="panel login" @submit.prevent="login">
      <h2>账号登录</h2>
      <label>用户名<input v-model="username" autocomplete="username" required maxlength="64" /></label>
      <label>密码<input v-model="password" type="password" autocomplete="current-password" required /></label>
      <button :disabled="busy">登录</button>
    </form>

    <template v-if="ready && auth.user">
      <div class="actions" aria-label="业务选择">
        <button :aria-pressed="tab === 'query'" :disabled="busy" @click="selectTab('query')">证书查询</button>
        <button v-if="auth.can('certificate:issue')" :aria-pressed="tab === 'issue'" :disabled="busy" @click="selectTab('issue')">颁发证书</button>
        <button v-if="auth.can('certificate:revoke')" :aria-pressed="tab === 'revoke'" :disabled="busy" @click="selectTab('revoke')">撤销证书</button>
        <button v-if="auth.can('certificate:list')" :aria-pressed="tab === 'list'" :disabled="busy" @click="selectTab('list'); listAll()">证书台账</button>
        <RouterLink v-if="auth.can('certificate:list')" class="statistics-link" to="/statistics">证书统计 →</RouterLink>
      </div>

      <form v-if="tab === 'query'" class="panel" @submit.prevent="search">
        <fieldset :disabled="busy">
        <h2>证书查询</h2>
        <label>查询方式<select v-model="queryType"><option value="cert">证书编号</option><option value="student">学生 ID 与姓名</option></select></label>
        <label v-if="queryType === 'cert'">证书编号<input v-model.trim="query.cert_id" required :maxlength="mode === 'chainmaker' ? 100 : 200" :pattern="mode === 'chainmaker' ? '[A-Za-z0-9._]+' : undefined" /></label>
        <template v-else>
          <label>学生 ID<input v-model.trim="query.student_id" required :maxlength="mode === 'chainmaker' ? 40 : 200" :pattern="mode === 'chainmaker' ? '[A-Za-z0-9._]+' : undefined" /></label>
          <label>姓名<input v-model.trim="query.name" required :maxlength="mode === 'chainmaker' ? 40 : 200" :pattern="mode === 'chainmaker' ? '[A-Za-z0-9._]+' : undefined" /></label>
          <p v-if="mode === 'chainmaker'">学生 ID 和姓名仅支持英文字母、数字、点或下划线；姓名请填写颁发时使用的拼音。</p>
        </template>
        <button :disabled="busy">查询</button>
        </fieldset>
      </form>

      <form v-if="tab === 'issue' && auth.can('certificate:issue')" class="panel" @submit.prevent="issue">
        <fieldset :disabled="busy || writePending">
        <h2>证书颁发</h2>
        <p v-if="mode === 'chainmaker'">学生 ID 和姓名限 1–40 位英文字母、数字、点或下划线；姓名使用拼音，院校及专业可以填写中文。</p>
        <div class="form-grid">
          <label>学生 ID<input v-model.trim="form.student_id" required :maxlength="mode === 'chainmaker' ? 40 : 200" :pattern="mode === 'chainmaker' ? '[A-Za-z0-9._]+' : undefined" placeholder="例如 TEST_001" /></label>
          <label>姓名<input v-model.trim="form.name" required :maxlength="mode === 'chainmaker' ? 40 : 200" :pattern="mode === 'chainmaker' ? '[A-Za-z0-9._]+' : undefined" placeholder="例如 ZhangSan" /></label>
          <label>学历<input v-model="form.eduction" required maxlength="200" /></label>
          <label>院校<input v-model="form.school_name" required maxlength="200" /></label>
          <label>专业<input v-model="form.major" required maxlength="200" /></label>
          <label>毕业日期<input v-model="form.graduation_date" type="date" :max="form.issue_date || undefined" required /></label>
          <label>颁发日期<input v-model="form.issue_date" type="date" :min="form.graduation_date || undefined" required /></label>
        </div>
        <button :disabled="busy || writePending">{{ mode === 'mock' ? '确认模拟颁发' : '确认颁发并上链' }}</button>
        </fieldset>
      </form>

      <form v-if="tab === 'revoke' && auth.can('certificate:revoke')" class="panel" @submit.prevent="revoke(revokeForm.cert_id, revokeForm.revoke_reason, true)">
        <fieldset :disabled="busy || writePending">
          <h2>撤销证书</h2>
          <p>请核对证书编号并填写原因。撤销后记录仍可查询，状态改为已撤销。</p>
          <label>证书编号<input v-model.trim="revokeForm.cert_id" required :maxlength="mode === 'chainmaker' ? 100 : 200" :pattern="mode === 'chainmaker' ? '[A-Za-z0-9._]+' : undefined" /></label>
          <label>撤销原因<textarea v-model.trim="revokeForm.revoke_reason" required maxlength="500" rows="3" /></label>
          <button :disabled="busy || writePending">{{ mode === 'mock' ? '确认模拟撤销' : '确认撤销并上链' }}</button>
        </fieldset>
      </form>

      <section v-if="tab === 'list' && auth.can('certificate:list')" class="panel">
        <div class="ledger-heading"><h2>全量证书台账</h2><button type="button" :disabled="busy" @click="listAll">刷新台账</button></div>
        <CertificateLedger v-if="rows.length" :certificates="rows" :busy="busy" :write-pending="writePending" @revoke="prepareRevoke" />
      </section>

      <div v-if="tab !== 'list'" class="results" aria-live="polite">
        <article v-for="certificate in rows" :key="certificate.cert_id" class="panel certificate">
          <div class="account"><h2>{{ certificate.name }} · {{ certificate.eduction }}</h2><strong>{{ statusLabel(certificate.status) }}</strong></div>
          <p>{{ certificate.school_name }} · {{ certificate.major }}</p>
          <RouterLink class="text-link" :to="{ name: 'certificate', params: { certId: certificate.cert_id } }">查看证书详情 / 导出</RouterLink>
          <dl>
            <dt>证书编号</dt><dd>{{ certificate.cert_id }}</dd>
            <dt>学生 ID</dt><dd>{{ certificate.student_id }}</dd>
            <dt>毕业 / 颁发日期</dt><dd>{{ certificate.graduation_date }} / {{ certificate.issue_date }}</dd>
            <dt>{{ mode === 'mock' ? '模拟颁发交易编号' : '颁发交易编号' }}</dt><dd>{{ certificate.tx_id }}</dd>
            <dt>内容哈希</dt><dd>{{ certificate.hash }}</dd>
            <dt>链上颁发组织</dt><dd>{{ certificate.issuer_org || '未记录' }}</dd>
            <template v-if="certificate.revoke_reason"><dt>撤销原因</dt><dd>{{ certificate.revoke_reason }}</dd></template>
            <template v-if="certificate.revoke_tx_id"><dt>撤销交易编号</dt><dd>{{ certificate.revoke_tx_id }}</dd></template>
          </dl>
          <form v-if="auth.can('certificate:revoke') && certificate.status === 'valid'" @submit.prevent="revoke(certificate.cert_id, reasons[certificate.cert_id] || '')">
            <label>撤销原因<input v-model.trim="reasons[certificate.cert_id]" :disabled="busy || writePending" required maxlength="500" /></label>
            <button :disabled="busy || writePending">{{ mode === 'mock' ? '确认撤销此模拟证书' : '确认撤销并上链' }}</button>
          </form>
        </article>
      </div>
    </template>
  </section>
</template>

<style scoped>
.workspace { max-width: 960px; margin: auto; }
.ledger-workspace { max-width: 1180px; }
fieldset { border: 0; margin: 0; padding: 0; min-width: 0; }
.simulation { margin: 24px 0; padding: 14px 18px; border: 1px solid var(--accent); border-radius: 10px; color: var(--accent); background: var(--accent-soft); }
.panel { margin-top: 24px; padding: 28px; border: 1px solid var(--border); border-radius: 14px; background: var(--surface); }
.login { max-width: 440px; }
h2 { font-size: 20px; margin-bottom: 12px; }
label { display: grid; gap: 8px; margin: 14px 0; }
input, select, textarea { width: 100%; min-width: 0; padding: 10px 12px; border: 1px solid var(--border); border-radius: 8px; color: var(--text); background: var(--page-bg); font: inherit; }
textarea { resize: vertical; }
.ledger-heading { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
button { padding: 10px 18px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); color: var(--accent); cursor: pointer; }
button:hover, button[aria-pressed='true'] { background: var(--accent-soft); border-color: var(--accent); }
button:disabled { opacity: .6; cursor: wait; }
.account, .actions { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin: 20px 0; }
.account { justify-content: space-between; }
.statistics-link { padding: 10px 18px; color: var(--accent); }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 24px; }
.feedback { margin: 18px 0; color: var(--accent); }
.pending { overflow-wrap: anywhere; }
.error { color: var(--text); border-left: 4px solid #d04a4a; padding-left: 12px; }
dl { display: grid; grid-template-columns: 150px 1fr; gap: 12px; }
dt { color: var(--muted); }
dd { margin: 0; overflow-wrap: anywhere; }
@media (max-width: 600px) { .form-grid, dl { grid-template-columns: 1fr; } .panel { padding: 20px; } }
</style>
