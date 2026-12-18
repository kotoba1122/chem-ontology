import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory('/app/'),
  routes: [
    { path: '/', redirect: '/projects' },
    { path: '/projects', name: 'home', component: () => import('@/views/HomeView.vue') },
    {
      path: '/p/:projectId',
      component: () => import('@/views/DashboardLayout.vue'),
      children: [
        { path: '', redirect: (to) => `/p/${to.params.projectId}/research` },
        { path: 'research', name: 'research', component: () => import('@/views/ResearchWorkspaceView.vue') },
        { path: 'molecules', name: 'molecules', component: () => import('@/views/MoleculesView.vue') },
        { path: 'molecules/:id', name: 'molecule-detail', component: () => import('@/views/MoleculeDetailView.vue') },
        { path: 'reactions', name: 'reactions', component: () => import('@/views/ReactionsView.vue') },
        { path: 'reactions/:id', name: 'reaction-detail', component: () => import('@/views/ReactionDetailView.vue') },
        { path: 'ontology', name: 'ontology', component: () => import('@/views/OntologySchemaView.vue') },
        { path: 'ontology-admin', name: 'ontology-admin', component: () => import('@/views/OntologyAdminView.vue') },
        { path: 'import', name: 'import', component: () => import('@/views/ImportView.vue') },
        { path: 'agent', name: 'agent', component: () => import('@/views/AgentChatView.vue') },
        { path: 'search', name: 'search', component: () => import('@/views/SearchView.vue') },
      ],
    },
  ],
})

export default router
