import { StorageClient } from '@supabase/storage-js';
import { api } from './client';
import { requireSupabase, requireSupabaseConfig } from '@lib/supabase';

export interface Draft {
  id: string;
  user_email: string;
  image_storage_path: string | null;
  urls: string[];
  ticket_url: string | null;
  location_hint: string | null;
  extra_context: string | null;
  created_at: string;
  updated_at: string;
}

export interface DraftInput {
  image_storage_path?: string | null;
  urls?: string[];
  ticket_url?: string | null;
  location_hint?: string | null;
  extra_context?: string | null;
}

interface DraftImageUrlResponse {
  signed_url: string;
  expires_in: number;
}

async function getAuthedStorageClient(): Promise<StorageClient> {
  const supabase = requireSupabase();
  const config = requireSupabaseConfig();
  const { data: { session } } = await supabase.auth.getSession();

  if (!session?.access_token) {
    throw new Error('Not authenticated');
  }

  return new StorageClient(`${config.supabase_url}/storage/v1`, {
    apikey: config.supabase_anon_key,
    Authorization: `Bearer ${session.access_token}`,
  });
}

export async function fetchDrafts(): Promise<Draft[]> {
  const supabase = requireSupabase();
  const { data, error } = await supabase
    .from('poster_drafts')
    .select('*')
    .order('updated_at', { ascending: false });

  if (error) throw new Error(error.message);
  return data ?? [];
}

export async function fetchDraft(id: string): Promise<Draft | null> {
  const supabase = requireSupabase();
  const { data, error } = await supabase
    .from('poster_drafts')
    .select('*')
    .eq('id', id)
    .single();

  if (error) {
    if (error.code === 'PGRST116') return null;
    throw new Error(error.message);
  }
  return data;
}

export async function createDraft(input: DraftInput): Promise<Draft> {
  const supabase = requireSupabase();
  const { data: { user } } = await supabase.auth.getUser();

  if (!user?.email) throw new Error('Not authenticated');

  const { data, error } = await supabase
    .from('poster_drafts')
    .insert({
      user_email: user.email,
      ...input,
    })
    .select()
    .single();

  if (error) throw new Error(error.message);
  return data;
}

export async function updateDraft(id: string, input: DraftInput): Promise<Draft> {
  const supabase = requireSupabase();
  const { data, error } = await supabase
    .from('poster_drafts')
    .update({
      ...input,
      updated_at: new Date().toISOString(),
    })
    .eq('id', id)
    .select()
    .single();

  if (error) throw new Error(error.message);
  return data;
}

export async function deleteDraft(id: string): Promise<void> {
  const supabase = requireSupabase();
  const storage = await getAuthedStorageClient();

  const draft = await fetchDraft(id);
  if (draft?.image_storage_path) {
    const { error: storageError } = await storage
      .from('drafts')
      .remove([draft.image_storage_path]);
    if (storageError) throw new Error(storageError.message);
  }

  const { error } = await supabase
    .from('poster_drafts')
    .delete()
    .eq('id', id);

  if (error) throw new Error(error.message);
}

export async function uploadDraftImage(file: Blob, filename: string): Promise<string> {
  const supabase = requireSupabase();
  const storage = await getAuthedStorageClient();
  const { data: { user } } = await supabase.auth.getUser();

  if (!user?.id) throw new Error('Not authenticated');

  const path = `${user.id}/${Date.now()}-${filename}`;
  const { error } = await storage
    .from('drafts')
    .upload(path, file, { upsert: true });

  if (error) throw new Error(error.message);
  return path;
}

export async function getDraftImageUrl(draftId: string): Promise<string> {
  const supabase = requireSupabase();
  const { data: { session } } = await supabase.auth.getSession();

  if (!session?.access_token) {
    throw new Error('Not authenticated');
  }

  const response = await api.get<DraftImageUrlResponse>(`/drafts/${draftId}/image-url`, {
    headers: {
      Authorization: `Bearer ${session.access_token}`,
    },
  });

  return response.signed_url;
}

export async function deleteDraftImage(path: string): Promise<void> {
  const storage = await getAuthedStorageClient();
  const { error } = await storage.from('drafts').remove([path]);
  if (error) throw new Error(error.message);
}
