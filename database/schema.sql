-- Thiên Mệnh Nhân Sinh – schema PostgreSQL (v1)
-- Quy ước: tiền Ngoại Giới lưu bằng đơn vị chuẩn hoá (Hạ phẩm Linh Thạch).
-- Mọi dữ liệu vật phẩm/tiền tệ/sức mạnh gắn world_id + version.

-- ═══════════════ NGƯỜI CHƠI & NGOẠI GIỚI ═══════════════
CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_banned BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS player_profiles (
    user_id BIGINT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    display_name TEXT,
    lifetimes_started INT NOT NULL DEFAULT 0,
    lifetimes_completed INT NOT NULL DEFAULT 0,
    total_turns BIGINT NOT NULL DEFAULT 0,
    settings JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS player_wallets (
    user_id BIGINT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    balance BIGINT NOT NULL DEFAULT 0 CHECK (balance >= 0),
    held BIGINT NOT NULL DEFAULT 0 CHECK (held >= 0),
    total_earned BIGINT NOT NULL DEFAULT 0,
    total_spent BIGINT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (held <= balance)
);

CREATE TABLE IF NOT EXISTS wallet_transactions (
    tx_id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('spend','earn','admin_grant','admin_revoke')),
    amount BIGINT NOT NULL CHECK (amount > 0),
    status TEXT NOT NULL CHECK (status IN ('pending','committed','rolled_back')),
    idempotency_key TEXT NOT NULL UNIQUE,
    reason TEXT NOT NULL DEFAULT '',
    ref_type TEXT,
    ref_id TEXT,
    balance_after BIGINT,
    meta JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    settled_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS wallet_tx_user_idx ON wallet_transactions (user_id, tx_id DESC);
CREATE INDEX IF NOT EXISTS wallet_tx_pending_idx ON wallet_transactions (created_at) WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS player_achievements (
    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    achievement_key TEXT NOT NULL,
    lifetime_id UUID,
    unlocked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, achievement_key)
);

CREATE TABLE IF NOT EXISTS player_titles (
    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    title_key TEXT NOT NULL,
    name TEXT NOT NULL,
    source_lifetime_id UUID,
    equipped BOOLEAN NOT NULL DEFAULT FALSE,
    unlocked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, title_key)
);

-- Kho Ngoại Giới: 5 bảng cùng cấu trúc (công pháp, thần thông, kỹ năng/tri thức, pháp bảo, thể chất)
DO $$
DECLARE t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['player_cultivation_library','player_techniques','player_skills','player_artifacts','player_physiques'] LOOP
    EXECUTE format($f$
      CREATE TABLE IF NOT EXISTS %I (
        asset_uid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
        asset_key TEXT NOT NULL,
        name TEXT NOT NULL,
        name_original TEXT,
        world_key TEXT NOT NULL,
        family TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT 'technique',
        category TEXT,
        grade INT NOT NULL DEFAULT 0,
        max_grade INT NOT NULL DEFAULT 1,
        grade_name TEXT,
        quantity INT NOT NULL DEFAULT 1,
        payload JSONB NOT NULL DEFAULT '{}',
        cross_world BOOLEAN NOT NULL DEFAULT TRUE,
        status TEXT NOT NULL DEFAULT 'owned' CHECK (status IN ('owned','carried','lost','destroyed')),
        source_lifetime_id UUID,
        locked_lifetime_id UUID,
        acquired_at TIMESTAMPTZ NOT NULL DEFAULT now()
      )$f$, t);
    EXECUTE format('CREATE INDEX IF NOT EXISTS %I ON %I (user_id, status)', t || '_user_idx', t);
  END LOOP;
END $$;

-- ═══════════════ THẾ GIỚI (đồng bộ từ World Registry) ═══════════════
CREATE TABLE IF NOT EXISTS worlds (
    world_id INT PRIMARY KEY,
    world_key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    han_name TEXT,
    current_version INT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS world_versions (
    world_id INT NOT NULL REFERENCES worlds(world_id),
    version INT NOT NULL,
    fingerprint TEXT NOT NULL,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (world_id, version)
);
CREATE TABLE IF NOT EXISTS world_profiles (
    world_id INT NOT NULL REFERENCES worlds(world_id),
    version INT NOT NULL,
    profile JSONB NOT NULL,
    PRIMARY KEY (world_id, version)
);
CREATE TABLE IF NOT EXISTS world_rules (
    world_id INT NOT NULL REFERENCES worlds(world_id), version INT NOT NULL,
    rule_key TEXT NOT NULL, rule_value JSONB NOT NULL,
    PRIMARY KEY (world_id, version, rule_key)
);
CREATE TABLE IF NOT EXISTS world_regions (
    world_id INT NOT NULL REFERENCES worlds(world_id), version INT NOT NULL,
    region_key TEXT NOT NULL, name TEXT NOT NULL,
    PRIMARY KEY (world_id, version, region_key)
);
CREATE TABLE IF NOT EXISTS world_history (
    history_id BIGSERIAL PRIMARY KEY,
    world_id INT NOT NULL REFERENCES worlds(world_id),
    title TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS world_economies (
    world_id INT NOT NULL REFERENCES worlds(world_id), version INT NOT NULL,
    base_currency TEXT NOT NULL, config JSONB NOT NULL DEFAULT '{}',
    PRIMARY KEY (world_id, version)
);
CREATE TABLE IF NOT EXISTS world_currencies (
    world_id INT NOT NULL REFERENCES worlds(world_id), version INT NOT NULL,
    currency_key TEXT NOT NULL, name TEXT NOT NULL, value BIGINT NOT NULL, kind TEXT NOT NULL,
    PRIMARY KEY (world_id, version, currency_key)
);
CREATE TABLE IF NOT EXISTS world_item_definitions (
    world_id INT NOT NULL REFERENCES worlds(world_id), version INT NOT NULL,
    item_key TEXT NOT NULL, item_id TEXT NOT NULL, name TEXT NOT NULL, category TEXT NOT NULL,
    grade INT NOT NULL DEFAULT 0, value BIGINT NOT NULL DEFAULT 0, description TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (world_id, version, item_key),
    UNIQUE (item_id, version)
);
CREATE TABLE IF NOT EXISTS world_power_systems (
    world_id INT NOT NULL REFERENCES worlds(world_id), version INT NOT NULL,
    system_key TEXT NOT NULL, name TEXT NOT NULL, family TEXT NOT NULL, realms JSONB NOT NULL,
    PRIMARY KEY (world_id, version)
);
CREATE TABLE IF NOT EXISTS world_professions (
    world_id INT NOT NULL REFERENCES worlds(world_id), version INT NOT NULL,
    profession_key TEXT NOT NULL, name TEXT NOT NULL,
    PRIMARY KEY (world_id, version, profession_key)
);
CREATE TABLE IF NOT EXISTS world_factions (
    world_id INT NOT NULL REFERENCES worlds(world_id), version INT NOT NULL,
    tier_key TEXT NOT NULL, name TEXT NOT NULL, rank INT NOT NULL,
    PRIMARY KEY (world_id, version, tier_key)
);

-- ═══════════════ NHÂN SINH ═══════════════
CREATE TABLE IF NOT EXISTS lifetimes (
    lifetime_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id BIGINT NOT NULL REFERENCES users(user_id),
    world_id INT NOT NULL REFERENCES worlds(world_id),
    world_version INT NOT NULL,
    difficulty TEXT NOT NULL,
    era TEXT NOT NULL,
    era_start_year INT NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','ended')),
    form TEXT NOT NULL DEFAULT 'random',
    previous_lifetime_id UUID,
    cost BIGINT NOT NULL DEFAULT 0,
    wallet_tx_id BIGINT,
    creation_token TEXT NOT NULL UNIQUE,
    seed BIGINT NOT NULL,
    current_seconds BIGINT NOT NULL DEFAULT 0,
    turns INT NOT NULL DEFAULT 0,
    state JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_action_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at TIMESTAMPTZ,
    ending_type TEXT,
    ending_summary TEXT,
    extraction_status TEXT NOT NULL DEFAULT 'none' CHECK (extraction_status IN ('none','pending','done','ineligible'))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_lifetime ON lifetimes (user_id) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS lifetimes_user_idx ON lifetimes (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS characters (
    character_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lifetime_id UUID NOT NULL UNIQUE REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    gender TEXT NOT NULL DEFAULT '?',
    race TEXT NOT NULL,
    identity TEXT NOT NULL,
    profession TEXT,
    faction TEXT,
    location TEXT NOT NULL DEFAULT '',
    wealth JSONB NOT NULL DEFAULT '{}',
    lifespan_years BIGINT NOT NULL,
    alive BOOLEAN NOT NULL DEFAULT TRUE,
    backstory TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS character_stats (
    character_id UUID NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    stat_key TEXT NOT NULL, value INT NOT NULL,
    PRIMARY KEY (character_id, stat_key)
);
CREATE TABLE IF NOT EXISTS character_traits (
    trait_id BIGSERIAL PRIMARY KEY,
    character_id UUID NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    kind TEXT NOT NULL, trait_key TEXT NOT NULL, name TEXT NOT NULL, data JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS character_traits_idx ON character_traits (character_id);
CREATE TABLE IF NOT EXISTS character_inventory (
    item_uid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    character_id UUID NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    item_id TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    grade INT NOT NULL DEFAULT 0,
    quantity INT NOT NULL DEFAULT 1 CHECK (quantity >= 0),
    status TEXT NOT NULL DEFAULT 'owned' CHECK (status IN ('owned','lost','destroyed','sold')),
    source TEXT NOT NULL DEFAULT 'found',
    meta JSONB NOT NULL DEFAULT '{}',
    acquired_seconds BIGINT NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS character_inventory_idx ON character_inventory (character_id, status);
CREATE TABLE IF NOT EXISTS character_skills (
    skill_uid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    character_id UUID NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    skill_key TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    grade INT NOT NULL DEFAULT 0,
    grade_name TEXT,
    layers INT NOT NULL DEFAULT 1,
    level INT NOT NULL DEFAULT 1,
    payload JSONB NOT NULL DEFAULT '{}',
    UNIQUE (character_id, skill_key)
);
CREATE TABLE IF NOT EXISTS character_relations (
    character_id UUID NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    npc_id UUID NOT NULL,
    relation TEXT NOT NULL,
    affinity INT NOT NULL DEFAULT 0 CHECK (affinity BETWEEN -100 AND 100),
    PRIMARY KEY (character_id, npc_id)
);
CREATE TABLE IF NOT EXISTS character_cultivation (
    character_id UUID PRIMARY KEY REFERENCES characters(character_id) ON DELETE CASCADE,
    power_system TEXT,
    realm_rank INT NOT NULL DEFAULT 0,
    realm_stage INT NOT NULL DEFAULT 1,
    progress REAL NOT NULL DEFAULT 0,
    breakthroughs INT NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS character_history (
    history_id BIGSERIAL PRIMARY KEY,
    character_id UUID NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    turn INT NOT NULL,
    game_seconds BIGINT NOT NULL,
    summary TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS character_history_idx ON character_history (character_id, history_id DESC);
CREATE TABLE IF NOT EXISTS character_memory (
    memory_id BIGSERIAL PRIMARY KEY,
    character_id UUID NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    game_seconds BIGINT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'event',
    content TEXT NOT NULL,
    importance INT NOT NULL DEFAULT 3 CHECK (importance BETWEEN 1 AND 10),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS character_memory_idx ON character_memory (character_id, importance DESC, memory_id DESC);

-- ═══════════════ NPC ═══════════════
CREATE TABLE IF NOT EXISTS npcs (
    npc_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    gender TEXT NOT NULL DEFAULT '?',
    race TEXT NOT NULL DEFAULT '',
    identity TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT '',
    relation_to_player TEXT NOT NULL DEFAULT '',
    personality JSONB NOT NULL DEFAULT '[]',
    goals JSONB NOT NULL DEFAULT '[]',
    location TEXT NOT NULL DEFAULT '',
    faction_key TEXT,
    realm_rank INT NOT NULL DEFAULT 0,
    born_seconds BIGINT NOT NULL,
    lifespan_seconds BIGINT NOT NULL,
    alive BOOLEAN NOT NULL DEFAULT TRUE,
    died_seconds BIGINT,
    death_cause TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS npcs_lifetime_idx ON npcs (lifetime_id, alive);
CREATE TABLE IF NOT EXISTS npc_stats (
    npc_id UUID NOT NULL REFERENCES npcs(npc_id) ON DELETE CASCADE,
    stat_key TEXT NOT NULL, value INT NOT NULL,
    PRIMARY KEY (npc_id, stat_key)
);
CREATE TABLE IF NOT EXISTS npc_relations (
    npc_id UUID NOT NULL REFERENCES npcs(npc_id) ON DELETE CASCADE,
    other_id UUID NOT NULL,
    other_kind TEXT NOT NULL DEFAULT 'npc',
    relation TEXT NOT NULL,
    affinity INT NOT NULL DEFAULT 0,
    PRIMARY KEY (npc_id, other_id)
);
CREATE TABLE IF NOT EXISTS npc_memory (
    memory_id BIGSERIAL PRIMARY KEY,
    npc_id UUID NOT NULL REFERENCES npcs(npc_id) ON DELETE CASCADE,
    game_seconds BIGINT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'event',
    content TEXT NOT NULL,
    importance INT NOT NULL DEFAULT 3 CHECK (importance BETWEEN 1 AND 10),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS npc_memory_idx ON npc_memory (npc_id, importance DESC, memory_id DESC);
CREATE TABLE IF NOT EXISTS npc_history (
    history_id BIGSERIAL PRIMARY KEY,
    npc_id UUID NOT NULL REFERENCES npcs(npc_id) ON DELETE CASCADE,
    game_seconds BIGINT NOT NULL,
    summary TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS npc_inventory (
    item_uid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    npc_id UUID NOT NULL REFERENCES npcs(npc_id) ON DELETE CASCADE,
    item_id TEXT NOT NULL, name TEXT NOT NULL, quantity INT NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS npc_lifecycle (
    npc_id UUID PRIMARY KEY REFERENCES npcs(npc_id) ON DELETE CASCADE,
    last_tick_seconds BIGINT NOT NULL DEFAULT 0,
    state JSONB NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS lifetime_factions (
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    faction_key TEXT NOT NULL,
    name TEXT NOT NULL,
    tier_key TEXT NOT NULL,
    power INT NOT NULL DEFAULT 50,
    alive BOOLEAN NOT NULL DEFAULT TRUE,
    founded_seconds BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (lifetime_id, faction_key)
);

-- ═══════════════ MÔ PHỎNG ═══════════════
CREATE TABLE IF NOT EXISTS simulation_sessions (
    session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    channel_id BIGINT, message_id BIGINT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_activity_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS simulation_events (
    event_id BIGSERIAL PRIMARY KEY,
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    game_seconds BIGINT NOT NULL,
    scope TEXT NOT NULL CHECK (scope IN ('world','personal','npc','faction')),
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS simulation_events_idx ON simulation_events (lifetime_id, event_id DESC);
CREATE TABLE IF NOT EXISTS simulation_choices (
    choice_id BIGSERIAL PRIMARY KEY,
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    turn INT NOT NULL,
    narrative TEXT NOT NULL DEFAULT '',
    options JSONB NOT NULL,
    chosen_index INT,
    free_text TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (lifetime_id, turn)
);
CREATE TABLE IF NOT EXISTS simulation_actions (
    action_id BIGSERIAL PRIMARY KEY,
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    turn INT NOT NULL,
    action_text TEXT NOT NULL,
    proposal JSONB NOT NULL,
    validation JSONB NOT NULL,
    outcome JSONB NOT NULL,
    time_cost_seconds BIGINT NOT NULL,
    ai_provider TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (lifetime_id, turn)
);
CREATE TABLE IF NOT EXISTS simulation_snapshots (
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    turn INT NOT NULL,
    state JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (lifetime_id, turn)
);
CREATE TABLE IF NOT EXISTS simulation_transactions (
    id BIGSERIAL PRIMARY KEY,
    lifetime_id UUID,
    user_id BIGINT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS simulation_costs (
    lifetime_id UUID PRIMARY KEY REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    wallet_tx_id BIGINT NOT NULL REFERENCES wallet_transactions(tx_id),
    amount BIGINT NOT NULL,
    breakdown JSONB NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS simulation_rewards (
    lifetime_id UUID PRIMARY KEY REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    wallet_tx_id BIGINT,
    amount BIGINT NOT NULL,
    breakdown JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ═══════════════ NHÂN QUẢ – LUÂN HỒI – DI SẢN ═══════════════
CREATE TABLE IF NOT EXISTS causality_records (
    cause_id BIGSERIAL PRIMARY KEY,
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    turn INT NOT NULL,
    game_seconds BIGINT NOT NULL,
    due_seconds BIGINT NOT NULL,
    cause TEXT NOT NULL,
    subject TEXT NOT NULL DEFAULT '',
    target TEXT NOT NULL DEFAULT '',
    consequence TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','manifested','resolved')),
    linked_event_id BIGINT
);
CREATE INDEX IF NOT EXISTS causality_due_idx ON causality_records (lifetime_id, status, due_seconds);
CREATE TABLE IF NOT EXISTS fate_records (
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    thread_key TEXT NOT NULL,
    kind TEXT NOT NULL,
    trigger_age_years INT NOT NULL,
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','triggered')),
    PRIMARY KEY (lifetime_id, thread_key)
);
CREATE TABLE IF NOT EXISTS reincarnation_records (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(user_id),
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    previous_lifetime_id UUID REFERENCES lifetimes(lifetime_id),
    form TEXT NOT NULL,
    detail JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS legacy_records (
    record_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL REFERENCES users(user_id),
    source_uid TEXT NOT NULL,
    asset_kind TEXT NOT NULL,
    asset_key TEXT NOT NULL,
    name TEXT NOT NULL,
    world_key TEXT NOT NULL,
    family TEXT NOT NULL,
    grade INT NOT NULL DEFAULT 0,
    max_grade INT NOT NULL DEFAULT 1,
    category TEXT,
    payload JSONB NOT NULL DEFAULT '{}',
    cross_world BOOLEAN NOT NULL DEFAULT TRUE,
    quantity INT NOT NULL DEFAULT 1,
    status TEXT NOT NULL CHECK (status IN ('available','claimed','unrecoverable','destroyed')),
    retention REAL NOT NULL DEFAULT 1,
    note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    claimed_at TIMESTAMPTZ,
    UNIQUE (lifetime_id, source_uid)
);
CREATE INDEX IF NOT EXISTS legacy_records_user_idx ON legacy_records (user_id, status);
CREATE TABLE IF NOT EXISTS legacy_claims (
    claim_id BIGSERIAL PRIMARY KEY,
    record_id UUID NOT NULL UNIQUE REFERENCES legacy_records(record_id),
    user_id BIGINT NOT NULL REFERENCES users(user_id),
    target_table TEXT NOT NULL,
    asset_uid UUID NOT NULL,
    claimed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS inheritance_loadouts (
    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    asset_table TEXT NOT NULL,
    asset_uid UUID NOT NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, asset_uid)
);
CREATE TABLE IF NOT EXISTS inheritance_records (
    id BIGSERIAL PRIMARY KEY,
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    asset_uid UUID,
    asset_kind TEXT NOT NULL,
    asset_name TEXT NOT NULL,
    compat_level TEXT NOT NULL,
    power_ratio REAL NOT NULL DEFAULT 0,
    detail JSONB NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS player_legacy (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    lifetime_id UUID NOT NULL REFERENCES lifetimes(lifetime_id) ON DELETE CASCADE,
    summary TEXT NOT NULL,
    stats JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (lifetime_id)
);

-- ═══════════════ AI ═══════════════
CREATE TABLE IF NOT EXISTS ai_providers (
    name TEXT PRIMARY KEY, kind TEXT NOT NULL, base_url TEXT, default_model TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE, priority INT NOT NULL DEFAULT 100
);
CREATE TABLE IF NOT EXISTS ai_models (
    provider TEXT NOT NULL REFERENCES ai_providers(name) ON DELETE CASCADE,
    model TEXT NOT NULL, price_in NUMERIC NOT NULL DEFAULT 0, price_out NUMERIC NOT NULL DEFAULT 0,
    PRIMARY KEY (provider, model)
);
CREATE TABLE IF NOT EXISTS ai_key_metadata (   -- KHÔNG bao giờ lưu API key, chỉ lưu dấu vân tay
    fingerprint TEXT PRIMARY KEY, provider TEXT NOT NULL, label TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE, failures INT NOT NULL DEFAULT 0, last_used_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS ai_usage_logs (
    id BIGSERIAL PRIMARY KEY,
    provider TEXT NOT NULL, model TEXT NOT NULL, role TEXT NOT NULL,
    prompt_tokens INT NOT NULL DEFAULT 0, completion_tokens INT NOT NULL DEFAULT 0,
    cost_usd NUMERIC NOT NULL DEFAULT 0, latency_ms INT NOT NULL DEFAULT 0,
    ok BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ai_usage_idx ON ai_usage_logs (created_at DESC);
CREATE TABLE IF NOT EXISTS ai_request_logs (
    id BIGSERIAL PRIMARY KEY, request_id TEXT NOT NULL, role TEXT NOT NULL, provider TEXT,
    status TEXT NOT NULL, error TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ai_fallback_logs (
    id BIGSERIAL PRIMARY KEY, request_id TEXT NOT NULL, from_provider TEXT NOT NULL, to_provider TEXT,
    reason TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ai_prompt_versions (
    name TEXT NOT NULL, version INT NOT NULL, template TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (name, version)
);

CREATE TABLE IF NOT EXISTS config_overrides (
    key TEXT PRIMARY KEY, value JSONB NOT NULL,
    updated_by BIGINT, updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
