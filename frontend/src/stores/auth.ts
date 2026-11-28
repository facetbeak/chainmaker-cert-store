import { ref } from 'vue'
import { defineStore } from 'pinia'
import { http } from '@/api/http'

interface User {
  id: number
  username: string
  role: 'query' | 'uni' | 'edu'
  permissions: string[]
}

interface Session {
  authenticated: boolean
  user: User | null
  csrf_token: string
}

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const token = ref('')
  const businessBusy = ref(false)

  function update(data: Session) {
    user.value = data.user
    token.value = data.csrf_token
  }

  async function refresh() {
    const { data } = await http.get<Session>('/auth/session')
    update(data)
  }

  async function login(username: string, password: string) {
    await refresh()
    const { data } = await http.post<Session>('/auth/login', { username, password }, {
      headers: { 'X-CSRF-Token': token.value },
    })
    update(data)
  }

  async function logout() {
    await refresh()
    if (!user.value) return
    const { data } = await http.post<Session>('/auth/logout', {}, {
      headers: { 'X-CSRF-Token': token.value },
    })
    update(data)
  }

  function can(permission: string) {
    return user.value?.permissions.includes(permission) ?? false
  }

  return { user, token, businessBusy, refresh, login, logout, can }
})
