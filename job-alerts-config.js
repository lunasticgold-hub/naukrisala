/* Job alerts backend config (SEO Phase 9).
   Fill these after running docs/supabase-job-alerts.sql in the NaukriSala
   Supabase project. The anon key is a public client key; row-level security
   allows inserts only. Leave empty and the form shows an honest WhatsApp
   fallback instead of pretending to save. See docs/job-alerts-setup.md. */
window.NS_JOB_ALERTS = {
  supabaseUrl: "",
  supabaseAnonKey: ""
};
