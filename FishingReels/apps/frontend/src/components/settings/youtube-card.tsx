import { useState } from "react"
import { MonitorPlay } from "lucide-react"

import type { YouTubeChannel, YouTubeIntegration } from "@/api/client"
import type { Pending } from "@/hooks/use-youtube-integration"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Icon } from "@/components/ui/icon"
import { Notice } from "@/components/ui/notice"

// Connect is a full-page navigation into Google's consent flow, never a fetch.
export const YOUTUBE_CONNECT_HREF = "/api/integrations/youtube/connect"

type YouTubeCardProps = {
  integration: YouTubeIntegration
  pending: Pending
  actionError: string | null
  onCheckLive: () => void
  onDisconnect: () => void
}

/** The YouTube connection card on the settings page (presentational). A
 *  connected integration always has a channel (the backend creates both
 *  together), so a missing channel falls through to Connect. */
function YouTubeCard({ integration, pending, actionError, onCheckLive, onDisconnect }: YouTubeCardProps) {
  const { status, channel } = integration
  return (
    <Card className="bg-cl-paper">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 font-display text-[22px] font-extrabold">
          <Icon icon={MonitorPlay} size={22} />
          YouTube
        </CardTitle>
        <CardDescription className="text-[15px] text-cl-ink/70">
          Connect your channel so Castline can stream to it.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {status === "connected" && channel ? (
          <Connected
            integration={integration}
            channel={channel}
            pending={pending}
            onCheckLive={onCheckLive}
            onDisconnect={onDisconnect}
          />
        ) : status === "revoked" ? (
          <>
            <Notice variant="info">
              Castline no longer has access to
              {channel ? <strong> {channel.title}</strong> : " your channel"}. Reconnect to stream
              to YouTube again.
            </Notice>
            <ConnectButton label="Reconnect YouTube" />
          </>
        ) : (
          <ConnectButton label="Connect YouTube" />
        )}
        {actionError && <Notice variant="error">{actionError}</Notice>}
      </CardContent>
    </Card>
  )
}

function ConnectButton({ label }: { label: string }) {
  return (
    <div>
      <Button variant="cta" asChild>
        <a href={YOUTUBE_CONNECT_HREF}>{label}</a>
      </Button>
    </div>
  )
}

function Connected({
  integration,
  channel,
  pending,
  onCheckLive,
  onDisconnect,
}: {
  integration: YouTubeIntegration
  channel: YouTubeChannel
  pending: Pending
  onCheckLive: () => void
  onDisconnect: () => void
}) {
  const [confirming, setConfirming] = useState(false)
  const busy = pending !== null

  return (
    <>
      <div className="flex items-center gap-3">
        {channel.thumbnail_url ? (
          <img
            src={channel.thumbnail_url}
            alt=""
            className="size-12 rounded-full border-2 border-cl-ink object-cover"
          />
        ) : (
          <span className="grid size-12 place-items-center rounded-full border-2 border-cl-ink bg-cl-sky">
            <Icon icon={MonitorPlay} size={20} />
          </span>
        )}
        <div className="min-w-0">
          <p className="m-0 truncate font-display text-[18px] font-extrabold">{channel.title}</p>
          {integration.google_email && (
            <p className="m-0 truncate text-[14px] text-cl-ink/70">{integration.google_email}</p>
          )}
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <LiveStatus enabled={channel.live_enabled} />
          {channel.live_checked_at && (
            <span className="text-[13px] text-cl-ink/60">
              Checked {new Date(channel.live_checked_at).toLocaleString()}
            </span>
          )}
        </div>
        {channel.live_enabled !== true && (
          <p className="m-0 text-[14px] text-cl-ink/80">
            Enabling live streaming happens on YouTube, and can take up to 24 hours the first
            time. It’s outside Castline’s control — check back here once it’s done.
          </p>
        )}
      </div>

      {confirming ? (
        <div className="flex flex-wrap items-center gap-3 rounded-md border-[2.5px] border-cl-ink bg-cl-sand p-3">
          <p className="m-0 flex-1 text-[15px]">
            Disconnect YouTube? Castline will no longer be able to stream to this channel.
          </p>
          <Button
            variant="destructive"
            size="sm"
            disabled={busy}
            onClick={() => {
              setConfirming(false)
              onDisconnect()
            }}
          >
            Disconnect
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setConfirming(false)}>
            Cancel
          </Button>
        </div>
      ) : (
        <div className="flex flex-wrap gap-3">
          <Button size="sm" disabled={busy} onClick={onCheckLive}>
            {pending === "check" ? "Checking…" : "Check again"}
          </Button>
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => setConfirming(true)}>
            {pending === "disconnect" ? "Disconnecting…" : "Disconnect"}
          </Button>
        </div>
      )}
    </>
  )
}

const LIVE_STATUS = {
  true: { label: "Live streaming enabled", className: "border-cl-moss bg-cl-moss text-cl-paper" },
  false: { label: "Live streaming not enabled", className: "border-cl-ink text-cl-ink" },
  null: { label: "Live streaming unknown", className: "border-cl-ink/40 text-cl-ink/60" },
} as const

function LiveStatus({ enabled }: { enabled: boolean | null }) {
  const { label, className } = LIVE_STATUS[`${enabled}`]
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-pill border-[1.5px] px-3 py-1 font-label text-[0.75rem] font-extrabold tracking-[0.1em] uppercase",
        className,
      )}
    >
      {label}
    </span>
  )
}

export { YouTubeCard }
