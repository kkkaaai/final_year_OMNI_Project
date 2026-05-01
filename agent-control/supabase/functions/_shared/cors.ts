// Shared CORS headers for all edge functions.
// Wildcard origin: primary client is a native Mac app (no Origin header).
// Restrict to specific origins if a web frontend is added.
export const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
};
