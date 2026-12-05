import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import AppShell from './components/AppShell.jsx'
import { Loading } from './components/ui.jsx'
import { roleHome, useAuth } from './context/AuthContext.jsx'
import Login from './pages/Login.jsx'
import Register from './pages/Register.jsx'
import PatientDashboard from './pages/patient/PatientDashboard.jsx'
import BookAppointment from './pages/patient/BookAppointment.jsx'
import MyAppointments from './pages/patient/MyAppointments.jsx'
import PatientRecommendations from './pages/patient/PatientRecommendations.jsx'
import DoctorDashboard from './pages/doctor/DoctorDashboard.jsx'
import DoctorAppointments from './pages/doctor/DoctorAppointments.jsx'
import DoctorRecommendations from './pages/doctor/DoctorRecommendations.jsx'
import Schedule from './pages/doctor/Schedule.jsx'
import Availability from './pages/doctor/Availability.jsx'
import AdminDashboard from './pages/admin/AdminDashboard.jsx'
import Queue from './pages/admin/Queue.jsx'
import AdminRecommendations from './pages/admin/AdminRecommendations.jsx'
import AdminAppointments from './pages/admin/AdminAppointments.jsx'
import Users from './pages/admin/Users.jsx'
import AuditLogs from './pages/admin/AuditLogs.jsx'
import Insights from './pages/admin/Insights.jsx'
import Capacity from './pages/admin/Capacity.jsx'
import SchedulerSettings from './pages/admin/SchedulerSettings.jsx'

function RequireRole({ role }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <div className="app-bg min-h-screen"><Loading /></div>
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  if (user.role !== role) return <Navigate to={roleHome[user.role]} replace />
  return <Outlet />
}

function GuestOnly() {
  const { user, loading } = useAuth()
  if (loading) return <div className="app-bg min-h-screen"><Loading /></div>
  if (user) return <Navigate to={roleHome[user.role]} replace />
  return <Outlet />
}

function Home() {
  const { user, loading } = useAuth()
  if (loading) return <div className="app-bg min-h-screen"><Loading /></div>
  return <Navigate to={user ? roleHome[user.role] : '/login'} replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route element={<GuestOnly />}>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
      </Route>

      <Route element={<RequireRole role="patient" />}>
        <Route path="/patient" element={<AppShell />}>
          <Route index element={<PatientDashboard />} />
          <Route path="book" element={<BookAppointment />} />
          <Route path="appointments" element={<MyAppointments />} />
          <Route path="recommendations" element={<PatientRecommendations />} />
        </Route>
      </Route>

      <Route element={<RequireRole role="doctor" />}>
        <Route path="/doctor" element={<AppShell />}>
          <Route index element={<DoctorDashboard />} />
          <Route path="appointments" element={<DoctorAppointments />} />
          <Route path="recommendations" element={<DoctorRecommendations />} />
          <Route path="schedule" element={<Schedule />} />
          <Route path="availability" element={<Availability />} />
        </Route>
      </Route>

      <Route element={<RequireRole role="admin" />}>
        <Route path="/admin" element={<AppShell />}>
          <Route index element={<AdminDashboard />} />
          <Route path="insights" element={<Insights />} />
          <Route path="queue" element={<Queue />} />
          <Route path="capacity" element={<Capacity />} />
          <Route path="settings" element={<SchedulerSettings />} />
          <Route path="recommendations" element={<AdminRecommendations />} />
          <Route path="appointments" element={<AdminAppointments />} />
          <Route path="users" element={<Users />} />
          <Route path="audit" element={<AuditLogs />} />
        </Route>
      </Route>

      <Route path="*" element={<Home />} />
    </Routes>
  )
}
