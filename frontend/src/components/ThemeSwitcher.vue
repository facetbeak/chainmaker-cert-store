<script setup lang="ts">
import { Monitor, Moon, Sunny } from '@element-plus/icons-vue'
import { useThemeStore } from '@/stores/theme'

const theme = useThemeStore()
const options = [
  { value: 'light', label: '浅色模式', icon: Sunny },
  { value: 'dark', label: '深色模式', icon: Moon },
  { value: 'system', label: '跟随系统', icon: Monitor },
] as const
</script>

<template>
  <div class="theme-switcher" role="group" aria-label="界面主题">
    <button
      v-for="option in options"
      :key="option.value"
      type="button"
      class="theme-option"
      :class="{ 'is-active': theme.preference === option.value }"
      :data-mode="option.value"
      :aria-label="option.label"
      :aria-pressed="theme.preference === option.value"
      @click="theme.preference = option.value"
    >
      <component :is="option.icon" class="theme-icon" aria-hidden="true" />
      <span class="theme-hint" aria-hidden="true">{{ option.label }}</span>
    </button>
  </div>
</template>

<style scoped>
.theme-switcher {
  display: inline-flex;
  flex-shrink: 0;
  gap: 4px;
  margin-left: auto;
  padding: 4px;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: var(--page-bg);
}

.theme-option {
  position: relative;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 10px;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  transition: background-color 160ms ease, color 160ms ease, box-shadow 160ms ease;
}

.theme-option:hover {
  color: var(--text);
  background: var(--accent-soft);
}

.theme-option.is-active {
  color: var(--accent);
  background: var(--surface);
  border-color: var(--border);
  box-shadow: 0 2px 5px rgb(0 0 0 / 8%);
}

.theme-option.is-active[data-mode='light'] { color: #a96113; }
.theme-option.is-active[data-mode='dark'] { color: #b6a2ff; }

.theme-option:focus-visible {
  outline-offset: 2px;
  z-index: 1;
}

.theme-icon { width: 19px; height: 19px; }

.theme-hint {
  position: absolute;
  top: calc(100% + 12px);
  left: 50%;
  z-index: 5;
  padding: 5px 10px;
  border: 1px solid var(--border);
  border-radius: 7px;
  background: var(--surface);
  color: var(--text);
  box-shadow: 0 4px 14px rgb(0 0 0 / 10%);
  font-size: 12px;
  white-space: nowrap;
  pointer-events: none;
  opacity: 0;
  visibility: hidden;
  transform: translate(-50%, -3px);
  transition: opacity 120ms ease, transform 120ms ease, visibility 120ms ease;
}

.theme-option:last-child .theme-hint { left: auto; right: 0; transform: translateY(-3px); }
.theme-option:hover .theme-hint,
.theme-option:focus-visible .theme-hint { opacity: 1; visibility: visible; transform: translate(-50%, 0); }
.theme-option:last-child:hover .theme-hint,
.theme-option:last-child:focus-visible .theme-hint { transform: translateY(0); }

@media (prefers-reduced-motion: reduce) {
  .theme-option, .theme-hint { transition: none; }
}
</style>
