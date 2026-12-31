import type { RouteObject } from 'react-router'
import { AppShell } from './components/AppShell'
import { RequireAccount } from './components/RequireAccount'
import { AnalysisPage } from './pages/AnalysisPage'
import { HistoryPage } from './pages/HistoryPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { PullRequestPage } from './pages/PullRequestPage'
import { PullRequestsPage } from './pages/PullRequestsPage'
import { RepositoriesPage } from './pages/RepositoriesPage'
import { StatusPage } from './pages/StatusPage'

export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      {
        element: <RequireAccount />,
        children: [
          { index: true, element: <RepositoriesPage /> },
          { path: 'repositories/:owner/:repo', element: <PullRequestsPage /> },
          { path: 'repositories/:owner/:repo/pulls/:number', element: <PullRequestPage /> },
          { path: 'analyses', element: <HistoryPage /> },
          { path: 'analyses/:id', element: <AnalysisPage /> },
        ],
      },
      { path: 'status', element: <StatusPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
