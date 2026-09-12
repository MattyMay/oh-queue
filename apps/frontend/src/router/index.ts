import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import HomeView from '../views/HomeView.vue'

/** The app's routes. Tests build their own router from them. */
export const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'home',
    component: HomeView,
  },
  {
    path: '/courses/:courseId(\\d+)',
    name: 'course',
    component: () => import('../views/CourseView.vue'),
    props: (route) => ({ courseId: Number(route.params.courseId) }),
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

export default router
