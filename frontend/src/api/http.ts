import axios from 'axios'

export const http = axios.create({
  baseURL: '/api',
  timeout: 15000,
  headers: { Accept: 'application/json' },
})

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    return error.response?.data?.error?.message || '服务连接失败，请检查后端服务和网络。'
  }
  return error instanceof Error ? error.message : '操作失败，请重试。'
}
