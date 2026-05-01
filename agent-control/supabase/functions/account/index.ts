// OMNI GTM: Account Info Endpoint
// Returns user profile + credit balance for the Mac app account view

import { authenticateRequest } from "../_shared/auth.ts";
import { corsHeaders } from "../_shared/cors.ts";

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }

  try {
    const authResult = await authenticateRequest(req);
    if (authResult instanceof Response) return authResult;
    const { user, supabase } = authResult;

    const { data: profile } = await supabase
      .from("profiles")
      .select("email, display_name, plan, created_at")
      .eq("id", user.id)
      .single();

    const { data: credits } = await supabase
      .from("credits")
      .select("balance_cents")
      .eq("user_id", user.id)
      .single();

    return new Response(
      JSON.stringify({
        user_id: user.id,
        email: profile?.email ?? user.email,
        display_name: profile?.display_name,
        plan: profile?.plan ?? "free",
        balance_cents: credits?.balance_cents ?? 0,
        created_at: profile?.created_at,
      }),
      { status: 200, headers: { ...corsHeaders, "Content-Type": "application/json" } },
    );
  } catch (err) {
    console.error("Account endpoint error:", err);
    return new Response(
      JSON.stringify({ error: "Internal error" }),
      { status: 500, headers: { ...corsHeaders, "Content-Type": "application/json" } },
    );
  }
});
