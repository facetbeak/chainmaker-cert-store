<script setup lang="ts">
import { DocumentChecked, Search, Tickets } from '@element-plus/icons-vue'

const services = [
  { title: '证书查询', description: '按证书编号，或学生 ID 与姓名查询证书内容和状态。', icon: Search },
  { title: '证书颁发', description: '高校或教育主管部门账号填写学生、院校、专业及日期信息，提交颁发证书。', icon: DocumentChecked },
  { title: '证书管理', description: '教育主管部门账号查看证书台账，填写原因后撤销证书。', icon: Tickets },
]
</script>

<template>
  <section class="hero" aria-labelledby="welcome-title">
    <div class="hero-copy">
      <h1 id="welcome-title">学历证书存证系统</h1>
      <p class="hero-description">登录工作台后，可根据账号权限查询、颁发和管理学历证书。</p>
      <RouterLink class="text-link" to="/workspace">进入业务工作台 <span aria-hidden="true">→</span></RouterLink>
    </div>
  </section>

  <section aria-labelledby="services-title">
    <div class="section-heading">
      <h2 id="services-title">功能说明</h2>
    </div>
    <div class="service-grid">
      <article v-for="service in services" :key="service.title" class="service-card">
        <div class="card-heading">
          <component :is="service.icon" class="service-icon" aria-hidden="true" />
        </div>
        <h3>{{ service.title }}</h3>
        <p>{{ service.description }}</p>
      </article>
    </div>
  </section>
</template>

