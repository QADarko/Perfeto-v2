# Database: SQLite and PostgreSQL

Perfeto uses **SQLite** by default (single file `.perfeto/perfeto.db`). For multi-instance or production scale, you can switch to **PostgreSQL** by setting `DATABASE_URL` and using the same schema below.

## SQLite (default)

- **Path:** `.perfeto/perfeto.db` (next to legacy `users.json`).
- **Schema:** Created automatically on first run; migrations add columns (e.g. `first_name`, `state`, `api_keys` table) without dropping data.

## PostgreSQL (when you scale)

To use PostgreSQL:

1. Create a database and user.
2. Set **DATABASE_URL** (e.g. `postgresql://user:pass@host:5432/perfeto`).
3. Run the schema (see below). The Python backend can use an optional `backend/db_pg.py` adapter that implements the same interface as `backend/db.py` (users, workspaces, runs, api_keys) so the rest of the app is unchanged.

### Schema (reference)

Tables match the SQLite layout so one codebase can support both.

**users**
- `email` TEXT PRIMARY KEY  
- `hashed_password` TEXT NOT NULL  
- `created_at` TIMESTAMP  
- `first_name`, `last_name`, `gender`, `phone`, `avatar_url` TEXT (nullable)

**workspaces**
- `(user_email, id)` PRIMARY KEY  
- `name` TEXT NOT NULL  
- `created_at` TIMESTAMP  

**runs**
- `id` TEXT PRIMARY KEY  
- `workspace_id`, `user_email`, `run_type` TEXT NOT NULL  
- `started_at`, `finished_at`, `json_path`, `html_path`, `status`, `targets`, `params`, `state` TEXT (nullable; `state`: queued / running / completed / failed for async)  
- `created_at` TIMESTAMP  
- Indexes: `workspace_id`, `user_email`, `started_at` (for run_count_since)

**api_keys**
- `id` TEXT PRIMARY KEY  
- `user_email` TEXT NOT NULL  
- `key_hash` TEXT NOT NULL  
- `name` TEXT NOT NULL  
- `created_at` TIMESTAMP  
- Indexes: `user_email`, `key_hash`

### Migration from SQLite

- Export users/workspaces/runs from SQLite (or use a migration script).
- Import into PostgreSQL with the same column names and types.
- Point the app at `DATABASE_URL` and use the PostgreSQL adapter.

An optional **backend/db_pg.py** can implement `get_connection()`, `init_schema()`, `user_get`, `user_create`, `workspace_list`, `run_insert`, `run_get`, `run_update`, `run_count_since`, `run_list`, and the `api_key_*` functions using `psycopg2` or SQLAlchemy. The main app chooses `db = db_pg` when `DATABASE_URL` is set.
