<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { CircleCheckFilled, CircleCloseFilled } from '@element-plus/icons-vue'
import axios from 'axios'
import { http, errorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import type { Certificate } from '@/types/certificate'

interface HashCheck {
  stored_hash: string
  computed_hash: string
  stored_hash_valid: boolean
  matches: boolean
  serialized: string
  byte_length: number
}

interface IntegrityResponse {
  mode: 'chainmaker'
  checked_at: string
  data: {
    certificate: Certificate
    algorithm: string
    original: HashCheck
    experiment: HashCheck | null
    changed_fields: string[]
  }
}

type EditableField = 'name' | 'eduction' | 'school_name' | 'major'
const props = defineProps<{ certificate: Certificate }>()
const emit = defineEmits<{ unauthorized: [] }>()
const auth = useAuthStore()
const result = ref<IntegrityResponse | null>(null)
const resultOverview = ref<HTMLElement | null>(null)
const busy = ref(false)
const error = ref('')
const field = ref<EditableField>('eduction')
const draft = ref('')
let controller: AbortController | undefined
let active = true
let revision = 0

const fieldOptions: { value: EditableField; label: string }[] = [
  { value: 'name', label: '姓名' }, { value: 'eduction', label: '学历' },
  { value: 'school_name', label: '院校' }, { value: 'major', label: '专业' },
]

function resetDraft() {
  draft.value = props.certificate[field.value]
  result.value = null
  error.value = ''
}

watch(field, resetDraft, { immediate: true })
watch(() => props.certificate, () => {
  revision += 1
  controller?.abort()
  busy.value = false
  resetDraft()
})

const checkedAt = computed(() => result.value
  ? new Date(result.value.checked_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
  : '')
const currentStatus = computed(() => {
  const status = result.value?.data.certificate.status
  return status === 'valid' ? '有效' : status === 'revoked' ? '已撤销' : '未知状态'
})
const versionChanged = computed(() => result.value &&
  (result.value.data.certificate.hash !== props.certificate.hash ||
   result.value.data.certificate.status !== props.certificate.status))

const comparisons = computed(() => {
  if (!result.value) return []
  const entries = [{ title: '链上记录重新计算的摘要', subject: '链上记录', check: result.value.data.original }]
  if (result.value.data.experiment) entries.push({ title: '修改副本后计算的摘要', subject: '修改后的副本', check: result.value.data.experiment })
  return entries.map((entry) => ({
    ...entry,
    differences: Array.from(entry.check.computed_hash).filter((character, index) => character !== entry.check.stored_hash[index]).length,
    groups: (entry.check.computed_hash.match(/.{1,8}/g) ?? []).map((group, groupIndex) =>
      Array.from(group).map((character, index) => ({
        character, different: character !== entry.check.stored_hash[groupIndex * 8 + index],
      }))),
  }))
})

async function verify(experiment = false) {
  if (busy.value) return
  const requestRevision = ++revision
  busy.value = true
  error.value = ''
  result.value = null
  controller = new AbortController()
  const options = { signal: controller.signal, timeout: 90000 }
  const url = `/certificates/${encodeURIComponent(props.certificate.cert_id)}/integrity`
  try {
    const response = experiment
      ? await http.post<IntegrityResponse>(`${url}/experiment`, { changes: { [field.value]: draft.value } },
        { ...options, headers: { 'X-CSRF-Token': auth.token } })
      : await http.get<IntegrityResponse>(url, options)
    if (active && requestRevision === revision) {
      result.value = response.data
      await nextTick()
      if (active && requestRevision === revision) resultOverview.value?.scrollIntoView({ block: 'nearest' })
    }
  } catch (failure) {
    if (active && requestRevision === revision) {
      error.value = errorMessage(failure)
      if (axios.isAxiosError(failure) && failure.response?.status === 401) emit('unauthorized')
    }
  } finally {
    if (active && requestRevision === revision) busy.value = false
  }
}

onBeforeUnmount(() => {
  active = false
  controller?.abort()
})
</script>

<template>
  <section class="integrity-panel" :aria-busy="busy">
    <div class="section-heading">
      <h2>SHA-256 完整性校验</h2>
      <button type="button" :disabled="busy" @click="verify()">校验链上记录</button>
    </div>
    <p class="muted">重新读取证书，按 cc71 合约的字段顺序将 hash 置空，再计算 SHA-256，与记录中的摘要对比。</p>
    <p v-if="busy" class="feedback" role="status">正在读取并校验证书…</p>
    <p v-if="error" class="feedback warning" role="alert">{{ error }}</p>

    <div v-if="result" ref="resultOverview" class="result-overview" role="status" aria-live="polite" aria-atomic="true">
      <div v-for="entry in comparisons" :key="entry.title" class="result-banner" :class="entry.check.matches ? 'passed' : 'failed'">
        <component :is="entry.check.matches ? CircleCheckFilled : CircleCloseFilled" class="result-icon" aria-hidden="true" />
        <div>
          <strong>{{ entry.subject }}校验{{ entry.check.matches ? '通过' : '未通过' }}</strong>
          <p>{{ !entry.check.stored_hash_valid ? '链上保存的摘要格式无效，无法确认一致。' : entry.check.matches ? '计算结果与链上保存的摘要一致。' : '计算结果与链上保存的摘要不一致。' }}</p>
        </div>
      </div>
      <p class="muted">校验时间：{{ checkedAt }}（北京时间） · 校验时证书状态：{{ currentStatus }}</p>
      <p v-if="versionChanged" class="feedback warning">校验时读取的版本与详情页不同，请刷新记录后再查看。</p>
      <p v-if="result.data.certificate.status === 'revoked'" class="feedback warning">该证书已撤销。摘要校验通过不改变撤销状态。</p>
    </div>

    <details class="experiment-form">
      <summary>修改副本并对比摘要</summary>
      <p class="muted">仅修改本次计算使用的副本，不保存数据，不颁发或撤销证书。</p>
      <form @submit.prevent="verify(true)">
        <label>对比字段<select v-model="field" :disabled="busy"><option v-for="option in fieldOptions" :key="option.value" :value="option.value">{{ option.label }}</option></select></label>
        <p class="original-value">详情中的原值：{{ certificate[field] }}</p>
        <label>副本中的值<input v-model="draft" :disabled="busy" required maxlength="200" @input="result = null" /></label>
        <div class="form-actions"><button :disabled="busy">计算副本摘要</button><button type="button" :disabled="busy" @click="resetDraft">恢复原值</button></div>
      </form>
    </details>

    <div v-if="result" class="check-results">
      <h3>链上保存的摘要</h3><code class="stored-hash">{{ result.data.original.stored_hash || '未记录' }}</code>
      <p v-if="!result.data.original.stored_hash_valid" class="feedback warning">链上摘要不是有效的 64 位小写十六进制字符串，无法判定为一致。</p>

      <section v-for="entry in comparisons" :key="entry.title" class="comparison">
        <h3>{{ entry.title }}</h3>
        <p class="verdict" :class="{ mismatch: !entry.check.matches }">{{ entry.check.matches ? '✓ 校验通过 · 摘要一致' : '✕ 校验未通过' }}</p>
        <div class="hash-groups" :aria-label="entry.check.computed_hash">
          <code v-for="(group, groupIndex) in entry.groups" :key="groupIndex" aria-hidden="true"><span v-for="(digit, index) in group" :key="index" :class="{ different: digit.different }">{{ digit.character }}</span></code>
        </div>
        <p class="muted">{{ entry.check.stored_hash_valid ? `与链上摘要有 ${entry.differences} 个十六进制字符不同。` : '链上摘要格式无效。' }} 标出的字符为差异位置。</p>
        <details><summary>查看参与计算的 JSON（UTF-8，{{ entry.check.byte_length }} 字节）</summary><pre>{{ entry.check.serialized }}</pre></details>
      </section>
      <p v-if="result.data.experiment && !result.data.changed_fields.length" class="feedback">副本的值与本次链上查询结果相同，没有实际修改字段。</p>
      <p v-if="!result.data.original.matches" class="feedback warning">原始记录摘要不一致，请核对记录内容与序列化规则，不能据此单独判断原因。</p>
      <p class="muted">校验结果说明内容与所存摘要是否一致，不代表对学历信息真实性的审核。</p>
    </div>
  </section>
</template>

<style scoped>
.integrity-panel {
  --pass-text: #17663e; --pass-bg: #ecf8f0; --pass-border: #83cba2;
  --fail-text: #9f2626; --fail-bg: #fff1f0; --fail-border: #e8a09a;
  margin-top: 24px; padding: 24px; border: 1px solid var(--border); border-radius: 12px; background: var(--surface);
}
:global(.dark) .integrity-panel {
  --pass-text: #8ce0ac; --pass-bg: #173628; --pass-border: #377a53;
  --fail-text: #ffb4ae; --fail-bg: #3e2328; --fail-border: #a45459;
}
.section-heading { margin: 0 0 12px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
h2 { font-size: 20px; } h3 { font-size: 15px; margin: 16px 0 8px; }
.muted { font-size: 14px; color: var(--muted); }
button { padding: 9px 16px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); color: var(--accent); cursor: pointer; }
button:hover { border-color: var(--accent); } button:disabled { opacity: .6; cursor: wait; }
summary { cursor: pointer; color: var(--accent); padding: 8px 0; }
.experiment-form { margin-top: 16px; padding-top: 8px; border-top: 1px solid var(--border); }
form { max-width: 560px; } label { display: block; margin: 12px 0; }
input, select { display: block; width: 100%; padding: 10px 12px; margin-top: 6px; color: var(--text); background: var(--page-bg); border: 1px solid var(--border); border-radius: 8px; font: inherit; }
.original-value { overflow-wrap: anywhere; font-size: 14px; }
.form-actions { display: flex; flex-wrap: wrap; gap: 12px; }
.feedback { margin: 12px 0; padding: 12px 16px; background: var(--accent-soft); }
.warning { border-left: 3px solid #b65c48; }
.result-overview { margin: 20px 0; scroll-margin: 20px; }
.result-banner { display: flex; align-items: center; gap: 14px; padding: 18px 20px; border: 1px solid; border-left-width: 5px; border-radius: 10px; margin-bottom: 12px; }
.result-banner.passed { color: var(--pass-text); background: var(--pass-bg); border-color: var(--pass-border); }
.result-banner.failed { color: var(--fail-text); background: var(--fail-bg); border-color: var(--fail-border); }
.result-banner strong { display: block; font-size: 20px; }
.result-banner p { margin-top: 4px; font-size: 14px; }
.result-icon { width: 32px; height: 32px; flex-shrink: 0; }
.check-results { border-top: 1px solid var(--border); margin-top: 20px; padding-top: 20px; }
.stored-hash { display: block; overflow-wrap: anywhere; font-size: 14px; }
.comparison { padding: 16px 0; border-bottom: 1px solid var(--border); }
.verdict { display: inline-block; padding: 4px 10px; border: 1px solid var(--pass-border); border-radius: 6px; font-weight: 600; color: var(--pass-text); background: var(--pass-bg); }
.verdict.mismatch { color: var(--fail-text); background: var(--fail-bg); border-color: var(--fail-border); }
.hash-groups { display: flex; flex-wrap: wrap; gap: 6px 12px; margin: 12px 0; }
.hash-groups code { font-size: 16px; letter-spacing: .04em; white-space: nowrap; }
.different { color: var(--fail-text); background: var(--fail-bg); text-decoration: underline; text-decoration-thickness: 2px; text-underline-offset: 3px; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px; background: var(--page-bg); padding: 12px; }
@media (max-width: 600px) { .integrity-panel { padding: 16px; } }
</style>
