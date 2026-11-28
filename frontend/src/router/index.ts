import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/profile', name: 'profile',
      component: () => import('../views/ProfileView.vue'),
      meta: { title: '用户信息' },
    },
    {
      path: '/certificates/:certId', name: 'certificate',
      component: () => import('../views/CertificateView.vue'),
      meta: { title: '证书详情' },
    },
    {
      path: '/statistics', name: 'statistics',
      component: () => import('../views/StatisticsView.vue'),
      meta: { title: '证书统计' },
    },
    {
      path: '/workspace', name: 'workspace',
      component: () => import('../views/WorkspaceView.vue'),
      meta: { title: '业务工作台' },
    },
    { path: '/', name: 'home', component: HomeView, meta: { title: '首页' } },
    {
      path: '/about',
      name: 'about',
      component: () => import('../views/AboutView.vue'),
      meta: { title: '使用说明' },
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      component: () => import('../views/NotFoundView.vue'),
      meta: { title: '页面不存在' },
    },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

router.afterEach((to) => {
  document.title = String(to.meta.title ?? '首页') + ' · 学历证书存证系统'
})

export default router

