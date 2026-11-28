<script setup lang="ts">
import { RouterLink } from 'vue-router'
import type { Certificate } from '@/types/certificate'

defineProps<{ certificates: Certificate[]; busy: boolean; writePending: boolean }>()
defineEmits<{ revoke: [certificate: Certificate] }>()

function dateLabel(value: string) {
  return /^\d{8}$/.test(value) ? `${value.slice(0, 4)}-${value.slice(4, 6)}-${value.slice(6, 8)}` : value
}

function statusLabel(status: string) {
  return status === 'valid' ? '有效' : status === 'revoked' ? '已撤销' : '未知状态'
}
</script>

<template>
  <div class="ledger-scroll" tabindex="0" role="region" aria-label="全量证书台账，窄屏可横向滚动">
    <table>
      <caption>共 {{ certificates.length }} 份证书；交易编号、哈希与撤销原因可在详情中查看。</caption>
      <thead><tr>
        <th scope="col">证书编号</th><th scope="col">学生 ID / 姓名</th><th scope="col">学历</th>
        <th scope="col">院校 / 专业</th><th scope="col">毕业日期</th><th scope="col">颁发日期</th>
        <th scope="col">状态</th><th scope="col">操作</th>
      </tr></thead>
      <tbody><tr v-for="certificate in certificates" :key="certificate.cert_id">
        <th scope="row" class="certificate-id">{{ certificate.cert_id }}</th>
        <td><div>{{ certificate.student_id }}</div><div>{{ certificate.name }}</div></td>
        <td>{{ certificate.eduction }}</td>
        <td><div>{{ certificate.school_name }}</div><div class="muted">{{ certificate.major }}</div></td>
        <td class="date">{{ dateLabel(certificate.graduation_date) }}</td><td class="date">{{ dateLabel(certificate.issue_date) }}</td>
        <td><span class="status" :class="{ valid: certificate.status === 'valid', revoked: certificate.status === 'revoked' }">{{ statusLabel(certificate.status) }}</span></td>
        <td class="row-actions">
          <RouterLink :to="{ name: 'certificate', params: { certId: certificate.cert_id } }">查看详情</RouterLink>
          <button v-if="certificate.status === 'valid'" type="button" :disabled="busy || writePending" @click="$emit('revoke', certificate)">撤销</button>
        </td>
      </tr></tbody>
    </table>
  </div>
</template>

<style scoped>
.ledger-scroll { overflow-x: auto; margin-top: 16px; }
table { width: 100%; min-width: 1000px; border-collapse: collapse; font-size: 14px; }
caption { text-align: left; color: var(--muted); padding: 0 0 14px; }
th, td { padding: 14px 12px; text-align: left; vertical-align: top; border-bottom: 1px solid var(--border); overflow-wrap: anywhere; }
thead { background: var(--accent-soft); }
th { font-weight: 500; }
.certificate-id { width: 220px; max-width: 220px; word-break: break-all; }
td { max-width: 200px; }
.date { white-space: nowrap; }
.muted { color: var(--muted); }
.status { white-space: nowrap; font-weight: 600; }
.valid { color: #247347; } .revoked { color: #a33333; }
:global(.dark) .valid { color: #8ce0ac; } :global(.dark) .revoked { color: #ffb4ae; }
.row-actions { min-width: 100px; }
.row-actions a { display: block; color: var(--accent); margin-bottom: 6px; }
button { padding: 4px 10px; font: inherit; border: 1px solid var(--border); border-radius: 6px; background: var(--surface); color: var(--text); cursor: pointer; }
button:disabled { opacity: .6; cursor: not-allowed; }
</style>
