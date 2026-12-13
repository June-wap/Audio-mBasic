from alembic import op

revision = "006"
down_revision = "005"


def upgrade():
    op.execute(
        """CREATE TABLE voice_profiles(
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            provider TEXT NOT NULL,
            model TEXT NOT NULL DEFAULT 'mock-vi-v1',
            voice_id TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'vi-VN',
            speaking_rate REAL NOT NULL DEFAULT 1.0 CHECK(speaking_rate BETWEEN 0.5 AND 2.0),
            pitch REAL NOT NULL DEFAULT 0.0 CHECK(pitch BETWEEN -12.0 AND 12.0),
            sample_rate INTEGER NOT NULL DEFAULT 24000,
            options_json TEXT NOT NULL DEFAULT '{}',
            credential_ref TEXT,
            description TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )"""
    )
    op.execute(
        """CREATE TABLE audio_runs(
            id TEXT PRIMARY KEY,
            request_key TEXT NOT NULL UNIQUE,
            request_hash TEXT NOT NULL DEFAULT '',
            story_id TEXT NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
            script_version INTEGER NOT NULL CHECK(script_version >= 1),
            approved_script_id TEXT NOT NULL REFERENCES artifacts(id),
            script_sha256 TEXT NOT NULL,
            voice_profile_id TEXT NOT NULL REFERENCES voice_profiles(id),
            voice_snapshot_json TEXT NOT NULL,
            mode TEXT NOT NULL CHECK(mode IN ('MOCK', 'LIVE')),
            status TEXT NOT NULL CHECK(status IN (
                'QUEUED', 'NORMALIZING', 'SYNTHESIZING', 'MERGING', 'ALIGNING',
                'WAITING_RETRY', 'PAUSED', 'COMPLETED', 'FAILED', 'CANCELLED'
            )),
            progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
            attempts INTEGER NOT NULL DEFAULT 0,
            lease_until REAL,
            heartbeat REAL,
            worker_id TEXT,
            fencing_token INTEGER NOT NULL DEFAULT 0,
            next_retry_at REAL NOT NULL DEFAULT 0,
            budget_microusd INTEGER,
            manifest_artifact_id TEXT REFERENCES artifacts(id),
            duration_ms INTEGER,
            cost_microusd INTEGER NOT NULL DEFAULT 0,
            error TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )"""
    )
    op.execute("CREATE INDEX audio_runs_story ON audio_runs(story_id, created_at DESC)")
    op.execute("CREATE INDEX audio_runs_ready ON audio_runs(status, next_retry_at)")

    op.execute(
        """CREATE TABLE audio_chunks(
            id TEXT PRIMARY KEY,
            audio_run_id TEXT NOT NULL REFERENCES audio_runs(id) ON DELETE CASCADE,
            ordinal INTEGER NOT NULL CHECK(ordinal >= 1),
            chapter_ordinal INTEGER NOT NULL CHECK(chapter_ordinal >= 1),
            text TEXT NOT NULL,
            text_sha256 TEXT NOT NULL,
            cache_key TEXT NOT NULL,
            cache_hit INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL CHECK(status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED')),
            attempts INTEGER NOT NULL DEFAULT 0,
            path TEXT,
            sha256 TEXT,
            start_ms INTEGER,
            end_ms INTEGER,
            duration_ms INTEGER,
            error TEXT,
            updated_at REAL NOT NULL,
            UNIQUE(audio_run_id, ordinal)
        )"""
    )
    op.execute("CREATE INDEX audio_chunks_cache ON audio_chunks(cache_key, status)")

    op.execute(
        """CREATE TABLE audio_exports(
            id TEXT PRIMARY KEY,
            audio_run_id TEXT NOT NULL REFERENCES audio_runs(id) ON DELETE CASCADE,
            kind TEXT NOT NULL CHECK(kind IN (
                'normalized_script.json', 'master.mp3', 'master.wav',
                'subtitles.srt', 'subtitles.ass', 'audio_manifest.json'
            )),
            artifact_id TEXT NOT NULL REFERENCES artifacts(id),
            created_at REAL NOT NULL,
            UNIQUE(audio_run_id, kind)
        )"""
    )

    op.execute(
        """CREATE TABLE tts_usage(
            id TEXT PRIMARY KEY,
            audio_run_id TEXT NOT NULL REFERENCES audio_runs(id) ON DELETE CASCADE,
            story_id TEXT NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
            chunk_ordinal INTEGER NOT NULL CHECK(chunk_ordinal >= 0),
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            mode TEXT NOT NULL CHECK(mode IN ('MOCK', 'LIVE')),
            characters INTEGER NOT NULL DEFAULT 0 CHECK(characters >= 0),
            billable_units INTEGER NOT NULL DEFAULT 0 CHECK(billable_units >= 0),
            cost_microusd INTEGER NOT NULL DEFAULT 0 CHECK(cost_microusd >= 0),
            saved_microusd INTEGER NOT NULL DEFAULT 0 CHECK(saved_microusd >= 0),
            cache_hit INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL CHECK(status IN ('reserved', 'committed', 'unknown', 'refunded')),
            created_at REAL NOT NULL
        )"""
    )
    op.execute("CREATE INDEX tts_usage_story ON tts_usage(story_id, created_at DESC)")
    op.execute("CREATE INDEX tts_usage_run ON tts_usage(audio_run_id, chunk_ordinal)")
