import { createClient } from '@supabase/supabase-js';

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL;
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;

export const supabase =
  supabaseUrl && supabaseAnonKey ? createClient(supabaseUrl, supabaseAnonKey) : null;

/**
 * Subscribe to Supabase Realtime updates when configured;
 * otherwise caller falls back to periodic polling.
 */
export function subscribeToTables(tables, onChange) {
  if (!supabase) return () => {};
  const channel = supabase.channel('officeops-live');
  tables.forEach((table) => {
    channel.on(
      'postgres_changes',
      { event: '*', schema: 'public', table },
      (payload) => onChange(table, payload)
    );
  });
  channel.subscribe();
  return () => {
    supabase.removeChannel(channel);
  };
}
