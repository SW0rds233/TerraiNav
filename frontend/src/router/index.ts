import { returnPath } from '../shared/auth/returnPath'
import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    redirect: '/dashboard/map-analysis'
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/LoginView.vue')
  },
  {
    path: '/about',
    name: 'about',
    component: () => import('../views/AboutView.vue')
  },
  {
    path: '/help',
    name: 'help',
    component: () => import('../views/HelpView.vue')
  },
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('../views/DashboardView.vue'),
    children: [
      {
      path: '',
      redirect: '/dashboard/map-analysis'  // 添加默认重定向
      },
      {
        path: 'map-analysis',
        name: 'map-analysis',
        component: () => import('../components/dashboard/InspectionWorkspace.vue'),
        meta: { title: '巡查编排', workbench: true }
      },
      {
        path: 'terrain-analysis',
        name: 'terrain-analysis',
        component: () => import('../components/dashboard/MapAnalysis.vue'),
        meta: { title: '地形分析', workbench: true }
      },
      {
        path: 'history',
        name: 'history',
        component: () => import('../components/dashboard/History.vue'),
        meta: { title: '历史记录' }
      },
      {
        path: 'settings',
        name: 'settings',
        component: () => import('../components/dashboard/Settings.vue'),
        meta: { title: '系统设置' }
      },
      {
        path: 'tutorial',
        name: 'tutorial',
        component: () => import('../components/dashboard/Tutorial.vue'),
        meta: { title: '使用教程' }
      }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach(to => {
  document.title = to.meta.title ? String(to.meta.title) + ' - TerraiNav' : 'TerraiNav地形适应无人机巡逻系统'
  const token = localStorage.getItem('terrainav_token')
  if ((to.matched.some(r => r.name === 'dashboard') || to.meta.requiresAuth) && !token) {
    return { name:'login', query:{ redirect:returnPath(to.fullPath) } }
  }
  if (to.name === 'login' && token && to.query.reauth !== '1') return returnPath(to.query.redirect)
})

export default router
