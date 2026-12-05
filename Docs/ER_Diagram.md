
```mermaid
---
title: Fishing Reels Model
---
erDiagram
    Angler {
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
        varchar display_name "120"
        varchar slug UK "80, unique, lowercased"
        text bio "nullable"
        varchar avatar_url "2048, nullable"
        angler_status status "default active"
        varchar home_state "2, US state code, nullable"
        varchar home_town "100, nullable"
    }

    Stream {
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
        stream_status status "default live"
        timestamptz started_at
        timestamptz ended_at "nullable"
        varchar playlist_path "255, relative to HLS root"
    }

    AnglerStream {
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
        uuid angler_id FK
        uuid stream_id FK "unique with angler_id"
    }

    StreamKey {
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
        varchar key UK "64, unique, the MediaMTX publish path"
        stream_key_type key_type "default angler"
        stream_key_status status "default active"
    }

    AnglerStreamKey {
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
        uuid angler_id FK
        uuid stream_key_id FK "unique, one angler per key"
    }

    User {
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
        varchar google_sub UK "255, OIDC subject - the identity key"
        varchar email "320, display/contact only, not an identity key"
        bool email_verified "default false"
        varchar display_name "120, nullable, from Google"
        varchar avatar_url "2048, nullable, from Google"
        user_type user_type "default angler"
        timestamptz last_login_at "nullable"
    }

    AnglerUser {
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
        uuid user_id FK "unique, a user claims at most one angler"
        uuid angler_id FK "unique, an angler is claimed by at most one user"
    }

    Angler ||--o{ AnglerStream : has
    AnglerStream }o--|| Stream : has

    Angler ||--o{ AnglerStreamKey : has
    AnglerStreamKey |o--|| StreamKey : is
    
    Angler ||--o{ AnglerHighlight : has
    AnglerHighlight ||--|| Highlight : is
    
    Tourney ||--|{ TourneyDay : has
    Tourney ||--o{ TourneyHighlight : has
    TourneyHighlight ||--|| Highlight : is
    TourneyDay ||--o{ TourneyDayHighlight : has
    TourneyDayHighlight ||--|| Highlight : is
    
    Tourney ||--o{ TourneyRankedPayout : has
    Tourney ||--o| TourneyResult : has
    TourneyResult ||--o{ TourneyRankedResult : has
    TourneyRankedResult |o--|| TourneyParticipant : is 
    TourneyRankedResult |o--o| TourneyRankedPayout : has
    
    
    TourneyDay ||--o{ TourneyStream : has
    TourneyStream }o--|| Stream : has
    Tourney ||--o{ TourneyParticipant : has
    TourneyParticipant }o--|| Angler : is
    TourneyParticipant ||--o{ TourneyParticipantCatch : has
    TourneyParticipantCatch }o--|| TourneyDay : has
    TourneyParticipantCatch ||--o| TourneyParticipantCatchHighlight : has
    TourneyParticipantCatchHighlight ||--|| Highlight : has
    TourneyParticipant ||--o{ TourneyParticipantPenalty : has
    TourneyParticipantPenalty }o--|| TourneyDay : has
    TourneyDay ||--o{ TourneyDayParticipant : has
    TourneyDayParticipant }o--|| TourneyParticipant : is
    
    
    Angler ||--o{ AnglerSponsor : has
    AnglerSponsor }o--|| Sponsor : is
    Sponsor ||--o{ SponsorAsset : has
    Tourney ||--o{ TourneySponsor : has
    TourneySponsor }o--|| Sponsor : is
    
    League ||--o{ LeagueAngler : has
    LeagueAngler }o--|| Angler : is
    League ||--o{ LeagueEvent : contains
    LeagueEvent |o--o| Tourney : is
    League ||--o{ LeagueHighlight : has
    LeagueHighlight ||--|| Highlight : is
    
    User ||--o| AnglerUser : is 
    AnglerUser |o--|| Angler : is
    User ||--o{ TourneyStaff : is 
    TourneyStaff }o--|| Tourney : has
```

## Conventions

- **Primary keys:** every table uses a UUID primary key.
- **Enum columns (not lookup tables):** the following are modeled as enum columns on their parent entity rather than separate tables, so they don't appear as entities above:
  - `Angler.status` — `active` | `hidden` | `archived` (native PG enum `angler_status`)
  - `Stream.status` — `live` | `ended` (native PG enum `stream_status`)
  - `StreamKey.key_type` — `angler` | `tourney` (native PG enum `stream_key_type`)
  - `StreamKey.status` — `active` | `revoked` (native PG enum `stream_key_status`)
  - `User.user_type` — `angler` | `tourney` | `admin` (native PG enum `user_type`; only `angler` is reachable via sign-in, `admin` is granted with `python -m app.cli make-admin`)
  - `SponsorAsset.asset_type`
  - `TourneyParticipantCatch.catch_type`

