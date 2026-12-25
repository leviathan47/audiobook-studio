-- Sonora cloud library foundation for Supabase.
-- Apply in the Supabase SQL editor after creating a project.
-- Audio objects live under: <auth.uid()>/<audiobook_id>/<filename>

create table if not exists public.audiobooks (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    title text not null check (char_length(title) between 1 and 200),
    original_filename text not null,
    voice text not null,
    characters integer not null default 0 check (characters >= 0),
    chapter_count integer not null default 0 check (chapter_count >= 0),
    status text not null default 'queued'
        check (status in ('queued', 'processing', 'completed', 'completed_with_errors', 'failed', 'interrupted')),
    progress_percent integer not null default 0 check (progress_percent between 0 and 100),
    completed_chapters integer not null default 0 check (completed_chapters >= 0),
    failed_chapters integer not null default 0 check (failed_chapters >= 0),
    audio_object_path text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists audiobooks_user_created_idx
    on public.audiobooks (user_id, created_at desc);

create table if not exists public.chapters (
    id uuid primary key default gen_random_uuid(),
    audiobook_id uuid not null references public.audiobooks(id) on delete cascade,
    user_id uuid not null references auth.users(id) on delete cascade,
    chapter_index integer not null check (chapter_index > 0),
    title text not null check (char_length(title) between 1 and 300),
    characters integer not null default 0 check (characters >= 0),
    status text not null default 'queued'
        check (status in ('queued', 'processing', 'completed', 'failed')),
    audio_object_path text,
    error text,
    unique (audiobook_id, chapter_index)
);

create index if not exists chapters_owner_book_idx
    on public.chapters (user_id, audiobook_id, chapter_index);

alter table public.audiobooks enable row level security;
alter table public.chapters enable row level security;

drop policy if exists "Users can read their audiobooks" on public.audiobooks;
create policy "Users can read their audiobooks"
    on public.audiobooks for select to authenticated
    using (user_id = (select auth.uid()));

drop policy if exists "Users can create their audiobooks" on public.audiobooks;
create policy "Users can create their audiobooks"
    on public.audiobooks for insert to authenticated
    with check (user_id = (select auth.uid()));

drop policy if exists "Users can update their audiobooks" on public.audiobooks;
create policy "Users can update their audiobooks"
    on public.audiobooks for update to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

drop policy if exists "Users can delete their audiobooks" on public.audiobooks;
create policy "Users can delete their audiobooks"
    on public.audiobooks for delete to authenticated
    using (user_id = (select auth.uid()));

drop policy if exists "Users can read their chapters" on public.chapters;
create policy "Users can read their chapters"
    on public.chapters for select to authenticated
    using (
        user_id = (select auth.uid())
        and exists (
            select 1 from public.audiobooks b
            where b.id = chapters.audiobook_id and b.user_id = (select auth.uid())
        )
    );

drop policy if exists "Users can create their chapters" on public.chapters;
create policy "Users can create their chapters"
    on public.chapters for insert to authenticated
    with check (
        user_id = (select auth.uid())
        and exists (
            select 1 from public.audiobooks b
            where b.id = chapters.audiobook_id and b.user_id = (select auth.uid())
        )
    );

drop policy if exists "Users can update their chapters" on public.chapters;
create policy "Users can update their chapters"
    on public.chapters for update to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

drop policy if exists "Users can delete their chapters" on public.chapters;
create policy "Users can delete their chapters"
    on public.chapters for delete to authenticated
    using (user_id = (select auth.uid()));

insert into storage.buckets (id, name, public)
values ('sonora-audio', 'sonora-audio', false)
on conflict (id) do update set public = false;

drop policy if exists "Users can read their Sonora audio" on storage.objects;
create policy "Users can read their Sonora audio"
    on storage.objects for select to authenticated
    using (
        bucket_id = 'sonora-audio'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

drop policy if exists "Users can upload their Sonora audio" on storage.objects;
create policy "Users can upload their Sonora audio"
    on storage.objects for insert to authenticated
    with check (
        bucket_id = 'sonora-audio'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

drop policy if exists "Users can update their Sonora audio" on storage.objects;
create policy "Users can update their Sonora audio"
    on storage.objects for update to authenticated
    using (
        bucket_id = 'sonora-audio'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    )
    with check (
        bucket_id = 'sonora-audio'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

drop policy if exists "Users can delete their Sonora audio" on storage.objects;
create policy "Users can delete their Sonora audio"
    on storage.objects for delete to authenticated
    using (
        bucket_id = 'sonora-audio'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );
