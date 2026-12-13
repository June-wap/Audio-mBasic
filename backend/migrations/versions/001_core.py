from alembic import op

revision = "001"
down_revision = None


def upgrade():
    for statement in SCHEMA.split(";"):
        if statement.strip():
            op.execute(statement)


SCHEMA = """
CREATE TABLE batches(
 id TEXT PRIMARY KEY, request_key TEXT NOT NULL UNIQUE, config_json TEXT NOT NULL,
 budget_microusd INTEGER NOT NULL, created_at REAL NOT NULL
);
CREATE TABLE stories(id TEXT PRIMARY KEY, title TEXT, genre_json TEXT,
 approved_script_id TEXT REFERENCES artifacts(id));
CREATE TABLE jobs(
 id TEXT PRIMARY KEY, batch_id TEXT NOT NULL REFERENCES batches(id),
 story_id TEXT NOT NULL REFERENCES stories(id), status TEXT NOT NULL,
 stage TEXT NOT NULL, config_snapshot TEXT NOT NULL, progress INTEGER DEFAULT 0,
 error TEXT, retry_count INTEGER DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE TABLE artifacts(
 id TEXT PRIMARY KEY, story_id TEXT NOT NULL REFERENCES stories(id), kind TEXT NOT NULL,
 version INTEGER NOT NULL, path TEXT UNIQUE NOT NULL, sha256 TEXT NOT NULL,
 parent_ids_json TEXT NOT NULL, created_at REAL NOT NULL, UNIQUE(story_id,kind,version)
);
CREATE TABLE steps(
 id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id), stage TEXT NOT NULL,
 unit_index INTEGER NOT NULL, input_hash TEXT NOT NULL, status TEXT NOT NULL,
 attempts INTEGER DEFAULT 0, lease_until REAL, heartbeat REAL, worker_id TEXT,
 fencing_token INTEGER DEFAULT 0, next_retry_at REAL DEFAULT 0,
 output_artifact_id TEXT REFERENCES artifacts(id), UNIQUE(job_id,stage,unit_index,input_hash)
);
CREATE INDEX ready ON steps(status,next_retry_at);
CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT REFERENCES jobs(id),
 status TEXT, stage TEXT, progress INTEGER, message TEXT, created_at REAL);
CREATE INDEX history ON events(job_id,id);
CREATE TABLE chapters(id TEXT PRIMARY KEY,story_id TEXT REFERENCES stories(id), ordinal INTEGER,
 artifact_id TEXT REFERENCES artifacts(id),state_artifact_id TEXT REFERENCES artifacts(id));
CREATE TABLE prompts(id INTEGER PRIMARY KEY,task TEXT,version INTEGER,template TEXT,schema_json TEXT,UNIQUE(task,version));
CREATE TABLE providers(id TEXT PRIMARY KEY,kind TEXT,base_url TEXT,credential_ref TEXT,enabled INTEGER DEFAULT 0);
CREATE TABLE routes(task TEXT PRIMARY KEY,primary_model TEXT,fallback_model TEXT,options_json TEXT);
CREATE TABLE usage(id INTEGER PRIMARY KEY,step_id INTEGER REFERENCES steps(id),attempt_id TEXT,
 provider TEXT,model TEXT,input_tokens INTEGER,output_tokens INTEGER,cost_microusd INTEGER,status TEXT);
CREATE TABLE assets(id TEXT PRIMARY KEY,path TEXT,sha256 TEXT,source TEXT,license TEXT,commercial_allowed INTEGER);
CREATE TABLE reviews(id INTEGER PRIMARY KEY,artifact_id TEXT REFERENCES artifacts(id),score INTEGER,issues_json TEXT,decision TEXT);
CREATE TABLE schedules(id TEXT PRIMARY KEY,config_json TEXT,timezone TEXT,next_run_at REAL,enabled INTEGER);
"""
