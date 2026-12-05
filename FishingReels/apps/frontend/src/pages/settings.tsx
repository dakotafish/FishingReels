import { useYouTubeIntegration } from "@/hooks/use-youtube-integration"
import { signInHref, useAuth } from "@/hooks/use-auth"
import { Wrap } from "@/components/layout/container"
import { YouTubeCard } from "@/components/settings/youtube-card"
import { Button } from "@/components/ui/button"
import { Notice } from "@/components/ui/notice"
import dotsBlue from "@/assets/brand/dots-blue.png"

const MUTED = "font-label text-[13px] tracking-[0.1em] text-cl-ink/60 uppercase"

function SettingsPage() {
  return (
    <>
      {/* Page header band */}
      <section className="relative overflow-hidden bg-cl-ink text-cl-paper">
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[length:480px] opacity-[0.22] mix-blend-screen"
          style={{ backgroundImage: `url(${dotsBlue})` }}
        />
        <Wrap className="relative py-9 max-[640px]:py-6">
          <h1 className="m-0 font-display text-[clamp(38px,4.4vw,64px)] leading-[0.95] font-extrabold tracking-[-0.015em] text-cl-sky">
            Settings
          </h1>
          <p className="mt-2.5 font-medium text-[16px] tracking-[0.09em] text-cl-seafoam uppercase max-[640px]:text-[12.5px]">
            Your account and connected services.
          </p>
        </Wrap>
      </section>

      <section className="bg-cl-sand py-[76px] max-[640px]:py-11">
        <Wrap>
          <div className="flex max-w-[720px] flex-col gap-6">
            <SettingsBody />
          </div>
        </Wrap>
      </section>
    </>
  )
}

function SettingsBody() {
  const { me, loading } = useAuth()

  if (loading) return <p className={MUTED}>Loading…</p>
  if (!me) {
    return (
      <div className="flex flex-col items-start gap-4">
        <p className="m-0 text-[17px]">Sign in to manage your account.</p>
        <Button variant="cta" asChild>
          <a href={signInHref("/settings")}>Sign in</a>
        </Button>
      </div>
    )
  }
  return (
    <>
      <h2 className="m-0 font-label text-[13px] font-extrabold tracking-[0.13em] text-cl-deep-blue uppercase">
        Connected accounts
      </h2>
      <YouTubeSection hasAngler={Boolean(me.angler)} />
    </>
  )
}

function YouTubeSection({ hasAngler }: { hasAngler: boolean }) {
  const youtube = useYouTubeIntegration(hasAngler)

  if (!hasAngler) {
    return (
      <Notice variant="info">
        Connecting YouTube needs an angler profile, and your account doesn’t have one yet. Ask a
        Castline admin to link you to your profile.
      </Notice>
    )
  }
  if (youtube.loading) return <p className={MUTED}>Loading…</p>
  if (!youtube.data) return <p className="text-cl-danger">Couldn’t load your YouTube connection.</p>
  return (
    <YouTubeCard
      integration={youtube.data}
      pending={youtube.pending}
      actionError={youtube.actionError}
      onCheckLive={youtube.checkLive}
      onDisconnect={youtube.disconnect}
    />
  )
}

export { SettingsPage }
