import { Link, Route, Routes } from 'react-router-dom'
import MainLayout from './layouts/MainLayout'
import HomePage from './pages/HomePage'
import AnalyzePage from './pages/AnalyzePage'
import DashboardPage from './pages/DashboardPage'
import AboutPage from './pages/AboutPage'
import SafetyTipsPage from './pages/SafetyTipsPage'
import LoginPage from './pages/LoginPage'
import SignupPage from './pages/SignupPage'
import FloodMapPage from './pages/FloodMapPage'
import PreparednessPage from './pages/PreparednessPage'
import ProtectedRoute from './components/ProtectedRoute'

export default function App() {
  return (
    <Routes>
      <Route element={<MainLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/safety-tips" element={<SafetyTipsPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />

        <Route path="/analyze" element={<ProtectedRoute><AnalyzePage /></ProtectedRoute>} />
        <Route path="/dashboard" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
        <Route path="/flood-map" element={<ProtectedRoute><FloodMapPage /></ProtectedRoute>} />
        <Route path="/preparedness" element={<ProtectedRoute><PreparednessPage /></ProtectedRoute>} />
        <Route path="*" element={<div className="page-container space-y-4 py-10">
          <h1 className="text-2xl font-bold text-brand-ocean">Page unavailable</h1>
          <Link to="/flood-map" className="font-semibold text-brand-ocean underline">Go to Flood Map</Link>
        </div>} />
      </Route>
    </Routes>
  )
}
