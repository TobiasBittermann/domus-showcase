import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { NavLink, Outlet, ScrollRestoration } from 'react-router'

import { authStatusQuery } from '../api/auth'
import { AuthGate } from './AuthGate'
import { HouseholdGate } from './HouseholdGate'
import { HouseholdSwitcher } from './HouseholdSwitcher'

type NavItem = { to: string; label: string; icon: string; end?: boolean }

const navItems: NavItem[] = [
  { to: '/', label: 'Start', icon: '🏠', end: true },
  { to: '/expenses', label: 'Ausgaben', icon: '💶' },
  { to: '/fixed-costs', label: 'Fixkosten', icon: '📅' },
  { to: '/stores', label: 'Geschäfte', icon: '🏪' },
  { to: '/shopping', label: 'Einkaufsliste', icon: '🛒' },
  { to: '/pantry', label: 'Vorrat', icon: '🥫' },
  { to: '/chores', label: 'Putzplan', icon: '🧹' },
  { to: '/calendar', label: 'Kalender', icon: '🗓️' },
  { to: '/mealplan', label: 'Essensplan', icon: '🍽️' },
  { to: '/recipes', label: 'Rezepte', icon: '📖' },
  { to: '/moments', label: 'Momente', icon: '📸' },
  { to: '/household', label: 'Haushalt', icon: '👥' },
]

// Only shown while someone is logged in
const accountItem: NavItem = { to: '/account', label: 'Konto', icon: '🔑' }

/**
 * Base layout with a sidebar. From tablet width up it is always visible; on
 * phones it slides in from the left as a drawer via the menu button.
 */
export function Layout() {
  return (
    <AuthGate>
      <AppShell />
    </AuthGate>
  )
}

function AppShell() {
  const loggedIn = Boolean(useQuery(authStatusQuery).data?.user)
  const items = loggedIn ? [...navItems, accountItem] : navItems
  const [menuOpen, setMenuOpen] = useState(false)
  useEffect(() => {
    if (!menuOpen) return
    const onKeyDown = (e: KeyboardEvent) => e.key === 'Escape' && setMenuOpen(false)
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [menuOpen])

  return (
    <div className="app">
      <button
        type="button"
        className="menu-button"
        aria-label="Menü öffnen"
        aria-controls="sidebar"
        aria-expanded={menuOpen}
        onClick={() => setMenuOpen(true)}
      >
        ☰
      </button>

      {menuOpen && <div className="sidebar-backdrop" onClick={() => setMenuOpen(false)} />}

      <aside id="sidebar" className={`sidebar${menuOpen ? ' open' : ''}`}>
        <div className="sidebar-brand">
          <img src="/favicon.svg" alt="" width={28} height={28} />
          <span>Domus</span>
        </div>
        <HouseholdSwitcher onDone={() => setMenuOpen(false)} />
        <nav aria-label="Hauptnavigation">
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className="nav-link"
              // Close the drawer after navigating
              onClick={() => setMenuOpen(false)}
            >
              <span className="nav-icon" aria-hidden="true">
                {item.icon}
              </span>
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
      </aside>

      <main className="app-main">
        <HouseholdGate>
          <Outlet />
        </HouseholdGate>
      </main>
      {/* New pages start at the top, back/forward restores the position */}
      <ScrollRestoration />
    </div>
  )
}
