import { createBrowserRouter } from 'react-router-dom'
import { AppLayout } from '../components/layout/AppLayout'
import { CalendarPage } from '../pages/CalendarPage'
import { DashboardPage } from '../pages/DashboardPage'
import { KnowledgeBasePage } from '../pages/KnowledgeBasePage'
import { LoginPage } from '../pages/LoginPage'
import { PlannerPage } from '../pages/PlannerPage'
import { ProgressPage } from '../pages/ProgressPage'
import { RecallPage } from '../pages/RecallPage'
import { RegisterPage } from '../pages/RegisterPage'
import { SettingsPage } from '../pages/SettingsPage'
import { StudyPage } from '../pages/StudyPage'
import { TestsPage } from '../pages/TestsPage'
import { GuestOnlyRoute, ProtectedRoute } from './routeGuards'

export const router = createBrowserRouter([
  {
    element: <GuestOnlyRoute />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
    ],
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { path: '/', element: <DashboardPage /> },
          { path: '/study', element: <StudyPage /> },
          { path: '/tests', element: <TestsPage /> },
          { path: '/plans', element: <PlannerPage /> },
          { path: '/progress', element: <ProgressPage /> },
          { path: '/recall', element: <RecallPage /> },
          { path: '/knowledge-base', element: <KnowledgeBasePage /> },
          { path: '/calendar', element: <CalendarPage /> },
          { path: '/settings', element: <SettingsPage /> },
        ],
      },
    ],
  },
])
