# LiteLLM Proxy + Postgres + Split Redis Deployment (v2 — Oracle Always Free A1 Flex)

**Target Hardware:** `VM.Standard.A1.Flex` (**2 ARM OCPUs, 12 GB RAM**, `linux/arm64`)  
**Status:** Patched v2 addressing all critical audit findings from v1 (supply-chain tag compromise, missing PostgreSQL for virtual keys, deprecated model IDs, missing `enforce_model_rate_limits`, and mixed-purpose Redis eviction risk).

---

## 1. What Changed From v1
* **Pinned signed image:** Replaced compromised floating tag `:main-latest` with verified LTS release `ghcr.io/berriai/litellm-database:v1.108.35` *(Oct 21, 2026 supply-chain incident affected `v1.107.0`, `latest`, `main-latest`, and `main-stable`)*. Verify image signature with `cosign` before pulling in production.
* **Added PostgreSQL (`postgres:16-alpine`):** Required for persistent virtual keys (`/key/generate`), budgets, and metadata. Added `LITELLM_SALT_KEY` for encrypting stored credentials.
* **Split Redis:** Separated `redis-cache` (`allkeys-lru` for prompt caching) from `redis-state` (`noeviction` for rate-limit counters & cooldowns) so memory pressure never silently evicts active limits.
* **Updated models & cross-provider fallback:** Replaced deprecated `gemini-2.5-flash` (deprecated Dec 1, 2026) and dead OpenRouter slug with `gemini/gemini-3.5-flash-lite` and a true cross-provider fallback (`openai/gpt-4.1-mini` using the declared `OPENAI_API_KEY`).
* **Enforced hard caps:** Added `optional_pre_call_checks: [enforce_model_rate_limits]` and aligned virtual-key RPM caps to the shared Gemini project tier.
* **Healthchecks & readiness:** Added `condition: service_healthy` dependencies, Docker log rotation, and switched monitoring advice to `/health/readiness`.

---

## 2. Directory Layout

```text
~/litellm-gateway/
├── docker-compose.yml
├── litellm_config.yaml
└── .env
```

---

## 3. Environment Variables (`.env`)

Replace all placeholders with real secrets. Keep **Gemini API keys** restricted to `generativelanguage.googleapis.com` (mandatory since June 19, 2026). **Back up `LITELLM_SALT_KEY` securely**—losing it makes encrypted DB credentials unreadable.

```env
# LiteLLM admin & encryption keys
LITELLM_MASTER_KEY=sk-litellm-master-CHANGE_ME_STRONG_RANDOM
LITELLM_SALT_KEY=sk-litellm-salt-CHANGE_ME_STRONG_RANDOM

# PostgreSQL credentials (required for /key/generate virtual keys & budgets)
POSTGRES_DB=litellm
POSTGRES_USER=litellm
POSTGRES_PASSWORD=CHANGE_ME_POSTGRES_SECRET
DATABASE_URL=postgresql://litellm:CHANGE_ME_POSTGRES_SECRET@postgres:5432/litellm

# Redis passwords
REDIS_CACHE_PASSWORD=CHANGE_ME_REDIS_CACHE_SECRET
REDIS_STATE_PASSWORD=CHANGE_ME_REDIS_STATE_SECRET

# Provider API keys (ONE properly tiered project/org per provider)
GEMINI_API_KEY=your_gemini_api_key_here
OPENAI_API_KEY=your_openai_api_key_here
```

---

## 4. Docker Compose (`docker-compose.yml`)

Tuned for **2 ARM OCPUs / 12 GB RAM** (~3.5 GB total container limits, leaving ~8.5 GB for OS and your backend app). All ports bind strictly to `127.0.0.1` so Docker does not bypass your firewall.

```yaml
services:
  postgres:
    image: postgres:16-alpine
    container_name: litellm-postgres
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    ports:
      - "127.0.0.1:5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 10s
      timeout: 5s
      retries: 5
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
    deploy:
      resources:
        limits:
          memory: 1G

  redis-cache:
    image: redis:7-alpine
    container_name: litellm-redis-cache
    restart: unless-stopped
    command:
      - "redis-server"
      - "--requirepass"
      - "${REDIS_CACHE_PASSWORD}"
      - "--maxmemory"
      - "256mb"
      - "--maxmemory-policy"
      - "allkeys-lru"
      - "--save"
      - ""
    ports:
      - "127.0.0.1:6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "-a", "${REDIS_CACHE_PASSWORD}", "ping"]
      interval: 10s
      timeout: 5s
      retries: 5
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
    deploy:
      resources:
        limits:
          memory: 320M

  redis-state:
    image: redis:7-alpine
    container_name: litellm-redis-state
    restart: unless-stopped
    command:
      - "redis-server"
      - "--requirepass"
      - "${REDIS_STATE_PASSWORD}"
      - "--maxmemory"
      - "128mb"
      - "--maxmemory-policy"
      - "noeviction"
      - "--appendonly"
      - "yes"
    ports:
      - "127.0.0.1:6380:6379"
    volumes:
      - redis_state_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "-a", "${REDIS_STATE_PASSWORD}", "ping"]
      interval: 10s
      timeout: 5s
      retries: 5
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
    deploy:
      resources:
        limits:
          memory: 256M

  litellm:
    # Pinned LTS release (NEVER use :main-latest or :latest after Oct 21, 2026 compromise)
    image: ghcr.io/berriai/litellm-database:v1.108.35
    container_name: litellm-proxy
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
      redis-cache:
        condition: service_healthy
      redis-state:
        condition: service_healthy
    ports:
      - "127.0.0.1:4000:4000"   # Expose externally ONLY behind Caddy/Nginx + HTTPS
    env_file:
      - .env
    volumes:
      - ./litellm_config.yaml:/app/config.yaml:ro
    command: ["--config", "/app/config.yaml", "--port", "4000", "--num_workers", "2"]
    logging:
      driver: "json-file"
      options:
        max-size: "20m"
        max-file: "5"
    deploy:
      resources:
        limits:
          memory: 2G

volumes:
  postgres_data:
  redis_state_data:
```

---

## 5. LiteLLM Config (`litellm_config.yaml`)

```yaml
model_list:
  # Primary model for live Customer Service
  - model_name: cs-primary
    litellm_params:
      model: gemini/gemini-3.5-flash-lite
      api_key: os.environ/GEMINI_API_KEY
      rpm: 60

  # Background model for 400-entity NPC simulation
  - model_name: npc-sim
    litellm_params:
      model: gemini/gemini-3.5-flash-lite
      api_key: os.environ/GEMINI_API_KEY
      rpm: 20

  # True cross-provider fallback (OpenAI, NOT Google via OpenRouter)
  - model_name: fallback-model
    litellm_params:
      model: openai/gpt-4.1-mini
      api_key: os.environ/OPENAI_API_KEY

router_settings:
  routing_strategy: simple-shuffle
  optional_pre_call_checks:
    - enforce_model_rate_limits
  num_retries: 2
  retry_after: 2
  allowed_fails: 3
  cooldown_time: 30
  redis_host: redis-state
  redis_port: 6379
  redis_password: os.environ/REDIS_STATE_PASSWORD
  fallbacks:
    - cs-primary: ["fallback-model"]
    - npc-sim: ["fallback-model"]

litellm_settings:
  cache: true
  cache_params:
    type: redis
    host: redis-cache
    port: 6379
    password: os.environ/REDIS_CACHE_PASSWORD
    ttl: 300   # Cache repeated FAQ / NPC world-state prompts for 5 minutes
  request_timeout: 30

general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
  database_url: os.environ/DATABASE_URL
  store_model_in_db: true
```

---

## 6. Start, Verify & Create Virtual Keys

```bash
cd ~/litellm-gateway
docker compose up -d
docker compose ps
```

Check **readiness** (validates DB connectivity, unlike `/health/liveliness`):

```bash
curl -s http://127.0.0.1:4000/health/readiness
```

### A. Customer Service Virtual Key (Protected Priority)
Combined virtual-key RPM (`45 + 15 = 60`) stays within the shared `GEMINI_API_KEY` limit:

```bash
curl -X POST http://127.0.0.1:4000/key/generate \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "key_alias": "customer-service-prod",
    "models": ["cs-primary", "fallback-model"],
    "rpm_limit": 45,
    "tpm_limit": 80000,
    "max_budget": 100.0,
    "budget_duration": "30d"
  }'
```

### B. 400-Entity NPC Simulation Virtual Key (Strictly Capped)

```bash
curl -X POST http://127.0.0.1:4000/key/generate \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "key_alias": "npc-world-sim",
    "models": ["npc-sim", "fallback-model"],
    "rpm_limit": 15,
    "tpm_limit": 20000,
    "max_budget": 20.0,
    "budget_duration": "30d"
  }'
```

---

## 7. Queueing & Operational Notes
* **Rate limiter ≠ job queue:** LiteLLM returns `429` when `rpm_limit` is exceeded. Place a lightweight async worker queue (e.g., `RQ`, `Celery`, or a Python `asyncio` + Redis queue with exponential backoff and jitter) between your 400-entity NPC simulation and LiteLLM.
* **Backups:** Run a daily `pg_dump` cron job to off-VM storage so Oracle idle reclamation or disk loss cannot wipe your virtual keys/budgets.
* **References:**
  * LiteLLM Security Incident (Oct 21, 2026): https://docs.litellm.ai/blog/security-incident-oct-21-2026
  * LiteLLM Releases (`v1.108.35`): https://docs.litellm.ai/release_notes/v1.108.35/v1-108-35
  * Virtual Keys: https://docs.litellm.ai/docs/proxy/virtual_keys
  * Load Balancing: https://docs.litellm.ai/docs/proxy/load_balancing
  * Health Endpoints: https://docs.litellm.ai/docs/proxy/health
  * Redis Cache: https://docs.litellm.ai/docs/proxy/caching_redis
  * Gemini Deprecations: https://aistudio.google.com/docs/deprecations