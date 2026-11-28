<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/api/http'

const auth = useAuthStore()
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
let active = true
const roles = { query: '查询机构', uni: '高校', edu: '教育主管部门' }
const permissions = [
  { key: 'certificate:query', label: '查询证书、查看详情与校验摘要' },
  { key: 'certificate:issue', label: '颁发证书' },
  { key: 'certificate:revoke', label: '撤销证书' },
  { key: 'certificate:list', label: '查看全量台账和证书统计' },
]
const availablePermissions = computed(() => permissions.filter((item) => auth.can(item.key)))

async function refresh() {
  if (loading.value) return
  loading.value = true
  loaded.value = false
  error.value = ''
  try {
    await auth.refresh()
    if (active) loaded.value = true
  } catch (failure) {
    if (active) error.value = errorMessage(failure)
  } finally {
    if (active) loading.value = false
  }
}

onMounted(refresh)
onBeforeUnmount(() => { active = false })
</script>

<template>
  <section class="profile" :aria-busy="loading">
    <h1>用户信息</h1>
    <p v-if="loading" role="status">正在读取用户信息…</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <button v-if="error" type="button" :disabled="loading" @click="refresh">重新读取</button>
    <div v-if="loaded && auth.user" class="profile-card">
      <dl><dt>用户名</dt><dd>{{ auth.user.username }}</dd><dt>账号角色</dt><dd>{{ roles[auth.user.role] }}</dd></dl>
      <h2>当前权限</h2>
      <ul><li v-for="permission in availablePermissions" :key="permission.key">{{ permission.label }}</li></ul>
    </div>
    <p v-else-if="loaded">请先在业务工作台登录。</p>
    <RouterLink class="text-link" to="/workspace">返回业务工作台</RouterLink>
  </section>
</template>

<style scoped>
.profile { max-width: 720px; margin: auto; }
.profile > p { margin: 20px 0; }
.profile-card { padding: 28px; margin: 24px 0; border: 1px solid var(--border); border-radius: 14px; background: var(--surface); }
dl { display: grid; grid-template-columns: 100px 1fr; gap: 16px; }
dt { color: var(--muted); } dd { margin: 0; overflow-wrap: anywhere; }
h2 { margin-top: 24px; font-size: 18px; }
ul { padding-left: 20px; } li { margin: 8px 0; }
.error { border-left: 3px solid #b43a3a; padding-left: 12px; }
button { padding: 10px 16px; color: var(--accent); background: var(--surface); border: 1px solid var(--border); border-radius: 8px; cursor: pointer; }
</style>
