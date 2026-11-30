create extension if not exists vector;
create extension if not exists pgcrypto;

create table if not exists documents (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  file_name text not null,
  file_type text not null,
  tags text[] not null default '{}',
  status text not null default 'indexed',
  chunk_count integer not null default 0,
  storage_path text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists document_chunks (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references documents(id) on delete cascade,
  content text not null,
  chunk_index integer not null,
  token_estimate integer not null default 0,
  embedding vector(1024) not null,
  created_at timestamptz not null default now()
);

create table if not exists chat_sessions (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  created_at timestamptz not null default now()
);

create table if not exists chat_messages (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references chat_sessions(id) on delete cascade,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  citations jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists document_chunks_embedding_idx
on document_chunks using ivfflat (embedding vector_cosine_ops)
with (lists = 100);

create index if not exists documents_created_at_idx on documents (created_at desc);
create index if not exists chat_messages_created_at_idx on chat_messages (created_at desc);

create or replace function match_document_chunks(
  query_embedding vector(1024),
  match_count int default 5,
  similarity_threshold float default 0.2
)
returns table (
  chunk_id uuid,
  document_id uuid,
  document_title text,
  content text,
  similarity float,
  chunk_index int
)
language sql
stable
as $$
  select
    document_chunks.id as chunk_id,
    documents.id as document_id,
    documents.title as document_title,
    document_chunks.content,
    1 - (document_chunks.embedding <=> query_embedding) as similarity,
    document_chunks.chunk_index
  from document_chunks
  join documents on documents.id = document_chunks.document_id
  where 1 - (document_chunks.embedding <=> query_embedding) >= similarity_threshold
  order by document_chunks.embedding <=> query_embedding
  limit match_count;
$$;

create table if not exists runtime_settings (
  id text primary key default 'default',
  embedding_base_url text not null,
  embedding_model text not null,
  embedding_dimensions integer not null check (embedding_dimensions between 128 and 10000),
  chat_base_url text not null,
  chat_model text not null,
  updated_at timestamptz not null default now()
);

alter table runtime_settings enable row level security;

-- Quality observability is backend-only; no public RLS policies.
create table if not exists answer_traces (
  id uuid primary key,
  question text not null,
  response jsonb not null,
  metadata jsonb not null,
  chat_model text not null,
  embedding_model text not null,
  created_at timestamptz not null default now()
);
create table if not exists answer_feedback (
  id uuid primary key default gen_random_uuid(),
  trace_id uuid not null references answer_traces(id) on delete cascade,
  helpful boolean not null,
  reason text not null check (reason in ('correct','missing_context','incorrect_answer','wrong_source','other')),
  created_at timestamptz not null default now()
);
alter table answer_traces enable row level security;
create unique index if not exists answer_feedback_trace_id_uidx
on answer_feedback (trace_id);
alter table answer_feedback enable row level security;

alter table documents
  add column if not exists embedding_model text not null default 'text-embedding-v3';
alter table documents
  add column if not exists embedding_dimensions integer not null default 1024;

-- RRF combines exact-token and semantic candidates without claiming an accuracy score.
create index if not exists document_chunks_fts_idx
on document_chunks using gin (to_tsvector('simple', content));
create or replace function match_document_chunks_hybrid_v2(
  query_embedding vector(1024), query_text text,
  match_count int default 5, similarity_threshold float default 0.2,
  expected_embedding_model text default 'text-embedding-v3',
  expected_embedding_dimensions int default 1024
)
returns table (
  chunk_id uuid, document_id uuid, document_title text, content text,
  similarity float, chunk_index int
)
language sql stable as $$
  with semantic as (
    select c.id, row_number() over (order by c.embedding <=> query_embedding) as rank
    from document_chunks c join documents d on d.id=c.document_id
    where d.status='indexed' and d.embedding_model=expected_embedding_model
      and d.embedding_dimensions=expected_embedding_dimensions
      and 1-(c.embedding <=> query_embedding) >= similarity_threshold
    order by c.embedding <=> query_embedding limit 20
  ), lexical_query as (
    select to_tsquery(
      'simple', string_agg(quote_literal(term), ' | ')
    ) as query
    from (
      select distinct term
      from regexp_split_to_table(lower(coalesce(query_text, '')), '[^[:alnum:]_]+') as term
      where length(term) >= 2
      limit 20
    ) terms
  ), lexical as (
    select c.id, row_number() over (
      order by ts_rank_cd(to_tsvector('simple', c.content), q.query) desc, c.id
    ) as rank
    from document_chunks c
    join documents d on d.id=c.document_id
    cross join lexical_query q
    where d.status='indexed' and d.embedding_model=expected_embedding_model
      and d.embedding_dimensions=expected_embedding_dimensions
      and to_tsvector('simple', c.content) @@ q.query
    order by rank limit 20
  ), fused as (
    select coalesce(s.id,l.id) as id,
      coalesce(1.0/(60+s.rank),0)+coalesce(1.0/(60+l.rank),0) as score
    from semantic s full outer join lexical l on s.id=l.id
  )
  select c.id, d.id, d.title, c.content,
    (1-(c.embedding <=> query_embedding))::float, c.chunk_index
  from fused f join document_chunks c on c.id=f.id join documents d on d.id=c.document_id
  order by f.score desc, c.id limit least(greatest(match_count,1),8);
$$;
