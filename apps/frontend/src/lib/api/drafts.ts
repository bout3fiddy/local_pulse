import { requireSupabase } from '@lib/supabase';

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
  
  const draft = await fetchDraft(id);
  if (draft?.image_storage_path) {
    await supabase.storage.from('drafts').remove([draft.image_storage_path]);
  }

  const { error } = await supabase
    .from('poster_drafts')
    .delete()
    .eq('id', id);

  if (error) throw new Error(error.message);
}

export async function uploadDraftImage(file: Blob, filename: string): Promise<string> {
  const supabase = requireSupabase();
  const { data: { user } } = await supabase.auth.getUser();
  
  if (!user?.id) throw new Error('Not authenticated');

  const path = `${user.id}/${Date.now()}-${filename}`;
  const { error } = await supabase.storage
    .from('drafts')
    .upload(path, file, { upsert: true });

  if (error) throw new Error(error.message);
  return path;
}

export async function getDraftImageUrl(path: string): Promise<string> {
  const supabase = requireSupabase();
  const { data } = supabase.storage.from('drafts').getPublicUrl(path);
  return data.publicUrl;
}

export async function deleteDraftImage(path: string): Promise<void> {
  const supabase = requireSupabase();
  const { error } = await supabase.storage.from('drafts').remove([path]);
  if (error) throw new Error(error.message);
}
