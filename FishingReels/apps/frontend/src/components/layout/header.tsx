import * as React from "react"
import {
  Info,
  LogIn,
  LogOut,
  Menu,
  Radio,
  Settings,
  UserRound,
  Users,
  X,
  type LucideIcon,
} from "lucide-react"

import type { Angler } from "@/api/client"
import { cn } from "@/lib/utils"
import { AnglerAvatar } from "@/components/angler/angler-avatar"
import { BadgeLive } from "@/components/ui/badge-live"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Icon } from "@/components/ui/icon"
import { EdgeGutter } from "@/components/layout/container"
import { Stripe } from "@/components/layout/stripe"
import logoBlue from "@/assets/brand/logo-blue.png"
import dotsBlue from "@/assets/brand/dots-blue.png"

type NavItem = { key: string; label: string }
type DrawerItem = NavItem & { icon: LucideIcon; badge?: string }

// Top-level nav uses one vocabulary across web and the drawer.
const NAV: NavItem[] = [
  { key: "anglers", label: "Anglers" },
  { key: "about", label: "About" },
]

const DRAWER: DrawerItem[] = [
  { key: "anglers", label: "Anglers", icon: Users },
  { key: "live", label: "Live", icon: Radio, badge: "On Air" },
  { key: "about", label: "About", icon: Info },
]

/** Who's signed in, as the header shows them (their angler, else their Google profile). */
type HeaderAccount = Pick<Angler, "id" | "display_name" | "avatar_url">

type HeaderProps = {
  active?: string
  /** Whether any stream is live right now — drives the LIVE / On Air badges. */
  live?: boolean
  onNav?: (key: string) => void
  /** Signed-in account; shows the avatar menu. */
  account?: HeaderAccount | null
  /** Where "Sign in" navigates (a full page load). Omit to hide sign-in, e.g.
   *  while the session is still loading. */
  signInHref?: string
  /** Opens the user's own angler profile; omitted if they don't have one. */
  onProfile?: () => void
  /** Opens account settings. */
  onSettings?: () => void
  onSignOut?: () => void
}

const NAV_TEXT =
  "font-label text-[12px] font-extrabold tracking-[0.13em] uppercase transition-colors"

const DRAWER_ITEM =
  "group flex cursor-pointer items-center gap-[15px] border-t border-cl-seafoam/15 px-2 py-5 text-left font-label text-[17px] font-extrabold tracking-[0.12em] uppercase transition-colors first:border-t-0"

function NavLink({
  item,
  active,
  onNav,
}: {
  item: NavItem
  active?: string
  onNav: (key: string) => void
}) {
  return (
    <button
      type="button"
      onClick={() => onNav(item.key)}
      className={cn(
        "cursor-pointer",
        NAV_TEXT,
        active === item.key ? "text-cl-sky" : "text-cl-near-black hover:text-cl-flame",
      )}
    >
      {item.label}
    </button>
  )
}

function DrawerLink({
  item,
  active,
  live,
  onNav,
}: {
  item: DrawerItem
  active?: string
  live?: boolean
  onNav: (key: string) => void
}) {
  const isActive = active === item.key
  return (
    <button
      type="button"
      onClick={() => onNav(item.key)}
      className={cn(
        DRAWER_ITEM,
        isActive ? "text-cl-sky" : "text-cl-paper hover:text-cl-sky",
      )}
    >
      <Icon
        icon={item.icon}
        className={cn(
          "transition-colors group-hover:text-cl-sky",
          isActive ? "text-cl-sky" : "text-cl-seafoam",
        )}
      />
      <span>{item.label}</span>
      {item.badge && live && (
        <BadgeLive className="ml-auto px-2.5 py-1 text-[10px]">{item.badge}</BadgeLive>
      )}
    </button>
  )
}

// A drawer row that isn't a nav destination: sign in (a real link — it starts
// a full-page OAuth redirect) or an account action.
function DrawerAction({
  icon,
  label,
  href,
  onClick,
}: {
  icon: LucideIcon
  label: string
  href?: string
  onClick?: () => void
}) {
  const content = (
    <>
      <Icon
        icon={icon}
        className="text-cl-seafoam transition-colors group-hover:text-cl-sky"
      />
      <span>{label}</span>
    </>
  )
  const className = cn(DRAWER_ITEM, "text-cl-paper hover:text-cl-sky")
  return href ? (
    <a href={href} className={className}>
      {content}
    </a>
  ) : (
    <button type="button" onClick={onClick} className={className}>
      {content}
    </button>
  )
}

function AccountMenu({
  account,
  onProfile,
  onSettings,
  onSignOut,
}: {
  account: HeaderAccount
  onProfile?: () => void
  onSettings?: () => void
  onSignOut?: () => void
}) {
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          aria-label="Account menu"
          className="cursor-pointer rounded-[10px] transition-opacity hover:opacity-85"
        >
          <AnglerAvatar
            angler={account}
            square={40}
            disc={28}
            fontSize={12}
            className="rounded-[10px] border-2 border-cl-ink"
          />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="min-w-44">
        <DropdownMenuLabel className="truncate">{account.display_name}</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {onProfile && (
          <DropdownMenuItem onSelect={onProfile}>
            <Icon icon={UserRound} size={16} />
            My profile
          </DropdownMenuItem>
        )}
        {onSettings && (
          <DropdownMenuItem onSelect={onSettings}>
            <Icon icon={Settings} size={16} />
            Settings
          </DropdownMenuItem>
        )}
        <DropdownMenuItem onSelect={onSignOut}>
          <Icon icon={LogOut} size={16} />
          Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function Header({
  active,
  live = false,
  onNav = () => {},
  account,
  signInHref,
  onProfile,
  onSettings,
  onSignOut,
}: HeaderProps) {
  const [menuOpen, setMenuOpen] = React.useState(false)

  // Lock body scroll while the drawer is open.
  React.useEffect(() => {
    document.body.style.overflow = menuOpen ? "hidden" : ""
    return () => {
      document.body.style.overflow = ""
    }
  }, [menuOpen])

  const go = (key: string) => {
    setMenuOpen(false)
    onNav(key)
  }

  return (
    <header
      data-slot="header"
      className="sticky top-0 z-50 overflow-x-clip bg-cl-paper"
    >
      <EdgeGutter className="flex items-center gap-7 pt-[26px] pb-[14px]">
        <img
          src={logoBlue}
          alt="Castline"
          onClick={() => onNav("home")}
          className="h-[97px] cursor-pointer max-[820px]:h-[58px]"
        />

        {/* Desktop nav */}
        <nav className="ml-auto flex items-center gap-[26px] max-[820px]:hidden">
          {NAV.map((item) => (
            <NavLink key={item.key} item={item} active={active} onNav={onNav} />
          ))}
          {live && (
            <>
              <span className="h-4 w-px bg-cl-ink/30" />
              <BadgeLive
                onClick={() => onNav("live")}
                className="cursor-pointer px-3 py-1.5 text-[11px]"
              >
                LIVE
              </BadgeLive>
            </>
          )}
          {account ? (
            <AccountMenu
              account={account}
              onProfile={onProfile}
              onSettings={onSettings}
              onSignOut={onSignOut}
            />
          ) : (
            signInHref && (
              <a href={signInHref} className={cn(NAV_TEXT, "text-cl-near-black hover:text-cl-flame")}>
                Sign in
              </a>
            )
          )}
        </nav>

        {/* Mobile cluster: pinned LIVE badge (when live) + hamburger */}
        <div className="ml-auto hidden items-center gap-3 max-[820px]:flex">
          {live && (
            <BadgeLive
              onClick={() => onNav("live")}
              className="cursor-pointer px-3 py-1.5 text-[11px]"
            >
              LIVE
            </BadgeLive>
          )}
          <button
            type="button"
            aria-label="Open menu"
            onClick={() => setMenuOpen(true)}
            className="flex size-11 cursor-pointer items-center justify-center text-cl-ink transition-colors hover:text-cl-flame"
          >
            <Icon icon={Menu} size={22} />
          </button>
        </div>
      </EdgeGutter>

      <Stripe />

      {/* Mobile drawer */}
      {menuOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Menu"
          className="fixed inset-0 z-[200] flex flex-col bg-cl-ink text-cl-paper"
        >
          <span
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-[length:380px] opacity-[0.18] mix-blend-screen"
            style={{ backgroundImage: `url(${dotsBlue})` }}
          />
          <div className="relative flex items-center px-[22px] pt-[22px] pb-[14px]">
            <img
              src={logoBlue}
              alt="Castline"
              onClick={() => go("home")}
              className="h-[42px] cursor-pointer"
            />
            <button
              type="button"
              aria-label="Close menu"
              onClick={() => setMenuOpen(false)}
              className="ml-auto flex size-11 cursor-pointer items-center justify-center text-cl-paper transition-colors hover:text-cl-seafoam"
            >
              <Icon icon={X} size={22} />
            </button>
          </div>

          <nav className="relative flex flex-col px-4 py-1.5">
            {DRAWER.map((item) => (
              <DrawerLink
                key={item.key}
                item={item}
                active={active}
                live={live}
                onNav={go}
              />
            ))}
          </nav>

          {(account || signInHref) && (
            <nav aria-label="Account" className="relative mt-4 flex flex-col border-t-[2.5px] border-cl-seafoam/25 px-4 py-1.5">
              {account ? (
                <>
                  {onProfile && (
                    <DrawerAction
                      icon={UserRound}
                      label="My profile"
                      onClick={() => {
                        setMenuOpen(false)
                        onProfile()
                      }}
                    />
                  )}
                  {onSettings && (
                    <DrawerAction
                      icon={Settings}
                      label="Settings"
                      onClick={() => {
                        setMenuOpen(false)
                        onSettings()
                      }}
                    />
                  )}
                  <DrawerAction
                    icon={LogOut}
                    label="Sign out"
                    onClick={() => {
                      setMenuOpen(false)
                      onSignOut?.()
                    }}
                  />
                </>
              ) : (
                <DrawerAction icon={LogIn} label="Sign in" href={signInHref} />
              )}
            </nav>
          )}

          <div className="relative mt-auto border-t-[2.5px] border-cl-flame pb-[26px]" />
        </div>
      )}
    </header>
  )
}

export { Header }
export type { HeaderAccount, HeaderProps }
