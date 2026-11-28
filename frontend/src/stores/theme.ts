import { computed, onScopeDispose, ref, watch } from 'vue'
import { defineStore } from 'pinia'

type ThemePreference = 'light' | 'dark' | 'system'
const storageKey = 'certificate.theme'

function readPreference(): ThemePreference {
  try {
    const saved = localStorage.getItem(storageKey)
    if (saved === 'light' || saved === 'dark') return saved
  } catch {
    // 禁用本地存储时仍允许切换主题，只是不保留选择。
  }
  return 'system'
}

export const useThemeStore = defineStore('theme', () => {
  const preference = ref<ThemePreference>(readPreference())
  const media = window.matchMedia('(prefers-color-scheme: dark)')
  const systemDark = ref(media.matches)
  const isDark = computed(() =>
    preference.value === 'system' ? systemDark.value : preference.value === 'dark',
  )

  function updateSystemTheme(event: MediaQueryListEvent) {
    systemDark.value = event.matches
  }

  media.addEventListener('change', updateSystemTheme)
  onScopeDispose(() => media.removeEventListener('change', updateSystemTheme))

  watch(isDark, (dark) => document.documentElement.classList.toggle('dark', dark), {
    immediate: true,
  })
  watch(preference, (value) => {
    try {
      localStorage.setItem(storageKey, value)
    } catch {
      // 存储失败不影响当前页面的外观。
    }
  })

  return { preference, isDark }
})

