<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRouter } from 'vue-router'
import { User, SwitchButton } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/api/http'
import ThemeSwitcher from '@/components/ThemeSwitcher.vue'

const auth = useAuthStore()
const router = useRouter()
const loggingOut = ref(false)
const accountError = ref('')
const roles = { query: '查询机构', uni: '高校', edu: '教育主管部门' }

async function logout() {
  if (loggingOut.value || auth.businessBusy) return
  loggingOut.value = true
  accountError.value = ''
  try {
    await auth.logout()
    await router.push('/workspace')
  } catch (failure) {
    accountError.value = errorMessage(failure)
  } finally {
    loggingOut.value = false
  }
}

onMounted(async () => {
  try { await auth.refresh() } catch (failure) { accountError.value = errorMessage(failure) }
})
</script>

<template>
  <a class="skip-link" href="#main-content">跳到主要内容</a>
  <div class="app-shell">
    <header class="site-header">
      <RouterLink class="site-title" to="/">学历证书存证系统</RouterLink>
      <nav class="main-nav" aria-label="主导航">
        <RouterLink to="/">首页</RouterLink>
        <RouterLink to="/about">使用说明</RouterLink>
        <RouterLink to="/workspace">业务工作台</RouterLink>
      </nav>
      <div class="header-tools">
        <div v-if="auth.user" class="header-account">
          <RouterLink class="account-profile" to="/profile" aria-label="查看用户信息">
            <span class="account-avatar"><User aria-hidden="true" /></span>
            <span class="account-identity"><strong :title="auth.user.username">{{ auth.user.username }}</strong><span>{{ roles[auth.user.role] }}</span></span>
          </RouterLink>
          <button class="logout-button" type="button" :disabled="loggingOut || auth.businessBusy" @click="logout">
            <SwitchButton aria-hidden="true" /><span>{{ loggingOut ? '退出中…' : '退出登录' }}</span>
          </button>
        </div>
        <RouterLink v-else class="header-login" to="/workspace">登录</RouterLink>
        <ThemeSwitcher />
      </div>
    </header>
    <p v-if="accountError" class="account-error" role="alert">{{ accountError }}</p>
    <main id="main-content" class="page-content" tabindex="-1">
      <RouterView :key="auth.user?.id ?? 'anonymous'" />
    </main>
    <footer class="site-footer">
      <span>基于长安链的学历证书存证</span>
      <span>可信记录 · 有据可查</span>
    </footer>
  </div>
</template>

