import { Outlet } from 'react-router-dom'
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import ThemeToggle from '../components/ThemeToggle'

export default function MainLayout() {
  return (
    <div>
      <Navbar />
      <main className="pt-20">
        <Outlet />
      </main>
      <Footer />
      <ThemeToggle />
    </div>
  )
}