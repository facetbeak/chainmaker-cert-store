<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init, use, type EChartsType } from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { EChartsOption } from 'echarts'
import { useThemeStore } from '@/stores/theme'

use([BarChart, LineChart, PieChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])

const props = defineProps<{ option: EChartsOption; label: string }>()
const theme = useThemeStore()
const container = ref<HTMLDivElement | null>(null)
let chart: EChartsType | undefined
let observer: ResizeObserver | undefined

function render() {
  if (!container.value) return
  chart?.dispose()
  chart = init(container.value, theme.isDark ? 'dark' : undefined)
  chart.setOption({ ...props.option, backgroundColor: 'transparent', animation: false })
}

onMounted(() => {
  render()
  observer = new ResizeObserver(() => chart?.resize())
  if (container.value) observer.observe(container.value)
})

watch(() => props.option, render, { deep: true })
watch(() => theme.isDark, render, { flush: 'post' })

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
})
</script>

<template>
  <div ref="container" class="chart" role="img" :aria-label="label" />
</template>

<style scoped>
.chart { width: 100%; height: 340px; min-width: 0; }
</style>
