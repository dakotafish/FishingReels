import { Route, Routes } from "react-router"

import { SiteLayout } from "@/components/layout/site-layout"
import { HomePage } from "@/pages/home"
import { AnglersPage } from "@/pages/anglers"
import { AnglerProfilePage } from "@/pages/angler-profile"
import { StreamsPage } from "@/pages/streams"
import { StreamWatchPage } from "@/pages/stream-watch"
import { SettingsPage } from "@/pages/settings"

// Route tree, kept separate from the BrowserRouter in App so tests can mount it
// inside a MemoryRouter.
function AppRoutes() {
  return (
    <Routes>
      <Route element={<SiteLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/anglers" element={<AnglersPage />} />
        <Route path="/anglers/:slug" element={<AnglerProfilePage />} />
        <Route path="/streams" element={<StreamsPage />} />
        <Route path="/streams/:id" element={<StreamWatchPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  )
}

export { AppRoutes }
