import {
  BarChart3, CalendarCheck, CalendarClock, CalendarPlus, ClipboardList, Clock, Gauge,
  History, LayoutDashboard, Lightbulb, ListOrdered, SlidersHorizontal, Sparkles, Users,
} from 'lucide-react'

export const NAV = {
  patient: [
    { to: '/patient', label: 'Dashboard', icon: LayoutDashboard, end: true },
    { to: '/patient/book', label: 'Book appointment', icon: CalendarPlus },
    { to: '/patient/appointments', label: 'My appointments', icon: CalendarCheck },
    { to: '/patient/recommendations', label: 'Recommendations', icon: Sparkles },
  ],
  doctor: [
    { to: '/doctor', label: 'Dashboard', icon: LayoutDashboard, end: true },
    { to: '/doctor/appointments', label: 'Appointments', icon: ClipboardList },
    { to: '/doctor/recommendations', label: 'Recommendations', icon: Sparkles },
    { to: '/doctor/schedule', label: 'Schedule', icon: CalendarClock },
    { to: '/doctor/availability', label: 'Availability', icon: Clock },
  ],
  admin: [
    { to: '/admin', label: 'Analytics', icon: BarChart3, end: true },
    { to: '/admin/insights', label: 'Insights', icon: Lightbulb },
    { to: '/admin/queue', label: 'Appointment queue', icon: ListOrdered },
    { to: '/admin/capacity', label: 'Capacity', icon: Gauge },
    { to: '/admin/recommendations', label: 'Recommendations', icon: Sparkles },
    { to: '/admin/appointments', label: 'Appointments', icon: CalendarCheck },
    { to: '/admin/users', label: 'Users', icon: Users },
    { to: '/admin/settings', label: 'Scheduler settings', icon: SlidersHorizontal },
    { to: '/admin/audit', label: 'Audit logs', icon: History },
  ],
}

export const ROLE_LABEL = { patient: 'Patient', doctor: 'Doctor', admin: 'Administrator' }
