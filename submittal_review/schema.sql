-- Run at every start, so each statement has to be safe to repeat.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS projects (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL REFERENCES projects ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('spec', 'submittal', 'drawings')),
    name text NOT NULL,       -- as uploaded. Shown to people, never used as a path
    sha256 text NOT NULL,     -- the file is stored under this
    pages int NOT NULL,
    sections jsonb,           -- specs only, filled in once the book has been read
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL REFERENCES projects ON DELETE CASCADE,
    submittal_id uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    section_asked text,       -- what the person chose, if anything
    named_product boolean NOT NULL DEFAULT false,  -- the person says it is the exact product the project names
    status text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'stopped', 'waiting', 'decided', 'failed')),
    error text NOT NULL DEFAULT '',
    title text NOT NULL,
    section text NOT NULL DEFAULT '',
    outcome text,             -- the draft while waiting, the person's once decided
    verdict jsonb,
    decided_at timestamptz,
    letter text,
    cost double precision NOT NULL DEFAULT 0,
    calls int NOT NULL DEFAULT 0,
    seconds double precision NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- For databases made before this column was there.
ALTER TABLE reviews ADD COLUMN IF NOT EXISTS named_product boolean NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS events (
    review_id uuid NOT NULL REFERENCES reviews ON DELETE CASCADE,
    seq int NOT NULL,
    body jsonb NOT NULL,
    PRIMARY KEY (review_id, seq)
);

-- One finished review whose findings a person changed. Each becomes a test case.
CREATE TABLE IF NOT EXISTS corrections (
    review_id uuid PRIMARY KEY REFERENCES reviews ON DELETE CASCADE,
    body jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS pages (
    document_id uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    page int NOT NULL,
    body text NOT NULL,
    -- 'simple' keeps model numbers and codes as they are. 'english' also matches word endings
    words tsvector GENERATED ALWAYS AS (to_tsvector('simple', body) || to_tsvector('english', body)) STORED,
    meaning vector(384),
    PRIMARY KEY (document_id, page)
);
CREATE INDEX IF NOT EXISTS pages_words ON pages USING gin (words);
