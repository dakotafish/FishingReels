import { Outlet, useLocation, useNavigate } from "react-router"

import { signInHref, useAuth } from "@/hooks/use-auth"
import { useLiveNow } from "@/hooks/use-live-now"
import { Header, type HeaderAccount } from "./header"
import { Footer } from "./footer"

// Maps the Header/Footer nav keys to routes. Sections that aren't built yet
// (about) fall back to home for now.
const ROUTES: Record<string, string> = {
  home: "/",
  anglers: "/anglers",
  about: "/",
  live: "/streams",
}

function SiteLayout() {
  const navigate = useNavigate()
  const live = useLiveNow()
  const { pathname, search } = useLocation()
  const { me, loading, signOut } = useAuth()
  const active =
    pathname === "/"
      ? "home"
      : pathname.startsWith("/anglers")
        ? "anglers"
        : pathname.startsWith("/streams")
          ? "live"
          : ""

  const onNav = (key: string) => navigate(ROUTES[key] ?? "/")

  // Show the claimed angler when there is one, else the Google profile.
  const account: HeaderAccount | null = me
    ? (me.angler ?? {
        id: me.user.id,
        display_name: me.user.display_name ?? me.user.email,
        avatar_url: me.user.avatar_url,
      })
    : null
  const anglerSlug = me?.angler?.slug

  return (
    <div className="flex min-h-screen flex-col">
      <Header
        active={active}
        live={live}
        onNav={onNav}
        account={account}
        // Hidden while loading so a signed-in user never sees "Sign in" flash.
        signInHref={loading ? undefined : signInHref(pathname + search)}
        onProfile={anglerSlug ? () => navigate(`/anglers/${anglerSlug}`) : undefined}
        onSignOut={signOut}
      />
      <main className="flex-1">
        <Outlet />
      </main>
      <Footer onNav={onNav} />
    </div>
  )
}

export { SiteLayout }
