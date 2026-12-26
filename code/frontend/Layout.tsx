import {useQuery} from '@tanstack/react-query'
import {Fragment, useEffect, useState} from 'react'
import type {IconType} from 'react-icons'
import {
    FiBookOpen,
    FiCalendar,
    FiCamera,
    FiCreditCard,
    FiHome,
    FiLogOut,
    FiMenu,
    FiMessageCircle,
    FiPackage,
    FiRepeat,
    FiShoppingCart,
    FiUsers,
} from 'react-icons/fi'
import {LuSparkles, LuUtensils} from 'react-icons/lu'
import {NavLink, Outlet, ScrollRestoration, useNavigate} from 'react-router'

import {authStatusQuery, useLogout} from '../../api/auth'
import type {AuthStatus} from '../../api/auth'
import {initials} from '../../lib/initials'
import {AssistantProvider} from '../assistant/AssistantProvider'
import {AuthGate} from '../auth/AuthGate'
import {HouseholdGate} from '../household/HouseholdGate'
import {HouseholdSwitcher} from '../household/HouseholdSwitcher'

type NavItem = { to: string; label: string; icon: IconType; end?: boolean }
type NavGroup = { title?: string; items: NavItem[] }
type User = NonNullable<AuthStatus['user']>

const navGroups: NavGroup[] = [
    {
        items: [
            {to: '/', label: 'Start', icon: FiHome, end: true},
            {to: '/expenses', label: 'Ausgaben', icon: FiCreditCard},
            {to: '/fixed-costs', label: 'Fixkosten', icon: FiRepeat},
            {to: '/assistant', label: 'Assistent', icon: FiMessageCircle},
        ],
    },
    {
        title: 'Alltag',
        items: [
            {to: '/calendar', label: 'Kalender', icon: FiCalendar},
            {to: '/chores', label: 'Putzplan', icon: LuSparkles},
        ],
    },
    {
        title: 'Küche',
        items: [
            {to: '/mealplan', label: 'Essensplan', icon: LuUtensils},
            {to: '/recipes', label: 'Rezepte', icon: FiBookOpen},
            {to: '/shopping', label: 'Einkaufsliste', icon: FiShoppingCart},
            {to: '/pantry', label: 'Vorrat', icon: FiPackage},
        ],
    },
    {
        title: 'Erinnerungen',
        items: [{to: '/moments', label: 'Momente', icon: FiCamera}],
    },
    {
        title: 'Verwaltung',
        items: [{to: '/household', label: 'Haushalt', icon: FiUsers}],
    },
]

/**
 * Base layout with a sidebar. From tablet width up it is always visible; on
 * phones it slides in from the left as a drawer via the menu button.
 */
export function Layout() {
    return (
        <AuthGate>
            <AppShell/>
        </AuthGate>
    )
}

function AppShell() {
    const user = useQuery(authStatusQuery).data?.user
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
                <FiMenu aria-hidden="true"/>
            </button>

            {menuOpen && <div className="sidebar-backdrop" onClick={() => setMenuOpen(false)}/>}

            <aside id="sidebar" className={`sidebar${menuOpen ? ' open' : ''}`}>
                <div className="sidebar-brand">
                    <img src="/favicon.svg" alt="" width={28} height={28}/>
                    <span>Domus</span>
                </div>
                <HouseholdSwitcher onDone={() => setMenuOpen(false)}/>
                <nav aria-label="Hauptnavigation">
                    {navGroups.map((group, i) => (
                        <Fragment key={group.title ?? i}>
                            {group.title && <div className="nav-section">{group.title}</div>}
                            {group.items.map((item) => (
                                <NavLink
                                    key={item.to}
                                    to={item.to}
                                    end={item.end}
                                    className="nav-link"
                                    // Close the drawer after navigating
                                    onClick={() => setMenuOpen(false)}
                                >
                                    <item.icon className="nav-icon" aria-hidden="true"/>
                                    <span>{item.label}</span>
                                </NavLink>
                            ))}
                        </Fragment>
                    ))}
                </nav>
                {user && <SidebarFooter user={user} onNavigate={() => setMenuOpen(false)}/>}
            </aside>

            <main className="app-main">
                <HouseholdGate>
                    <AssistantProvider>
                        <Outlet/>
                    </AssistantProvider>
                </HouseholdGate>
            </main>
            {/* New pages start at the top, back/forward restores the position */}
            <ScrollRestoration/>
        </div>
    )
}

/** Avatar and name link to the account page; logout next to it. */
function SidebarFooter({user, onNavigate}: { user: User; onNavigate: () => void }) {
    const logout = useLogout()
    const navigate = useNavigate()
    return (
        <div className="sidebar-footer">
            <NavLink to="/account" className="sidebar-account" onClick={onNavigate}>
        <span className="avatar" aria-hidden="true">
          {initials(user.display_name)}
        </span>
                <span className="sidebar-account-name">{user.display_name}</span>
            </NavLink>
            <button
                type="button"
                className="icon-button"
                aria-label="Abmelden"
                title="Abmelden"
                disabled={logout.isPending}
                onClick={() => logout.mutate(undefined, {onSuccess: () => navigate('/login')})}
            >
                <FiLogOut aria-hidden="true"/>
            </button>
        </div>
    )
}
