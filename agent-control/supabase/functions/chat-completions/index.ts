// OMNI GTM: Chat Completions Proxy
// Deducts credits atomically, forwards to Mistral API, reconciles actual cost

import { authenticateRequest } from "../_shared/auth.ts";
import { corsHeaders } from "../_shared/cors.ts";
import { requireEnv } from "../_shared/env.ts";

const MISTRAL_API_KEY = requireEnv("MISTRAL_API_KEY");
const MISTRAL_MODEL = Deno.env.get("MISTRAL_MODEL") ?? "mistral-large-latest";
const MISTRAL_ENDPOINT = "https://api.mistral.ai/v1/chat/completions";

const MAX_TOKENS_CAP = 2048;
const PRE_DEDUCT_CENTS = 5;

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }

  try {
    // 1. Authenticate
    const authResult = await authenticateRequest(req);
    if (authResult instanceof Response) return authResult;
    const { user, supabase } = authResult;

    // 2. Pre-deduct credits atomically BEFORE calling upstream
    const { data: deducted } = await supabase.rpc("deduct_credits", {
      p_user_id: user.id,
      p_cost_cents: PRE_DEDUCT_CENTS,
    });

    if (!deducted) {
      return new Response(
        JSON.stringify({ error: "Insufficient credits" }),
        { status: 402, headers: { ...corsHeaders, "Content-Type": "application/json" } },
      );
    }

    // 3. Validate and sanitize request body
    const body = await req.json();
    const sanitizedBody: Record<string, unknown> = {
      model: MISTRAL_MODEL,
      messages: body.messages,
      max_tokens: Math.min(body.max_tokens ?? 1024, MAX_TOKENS_CAP),
      temperature: body.temperature ?? 0.1,
      stream: false,
    };
    if (body.response_format) {
      sanitizedBody.response_format = body.response_format;
    }

    // 4. Forward to Mistral API
    const mistralResponse = await fetch(MISTRAL_ENDPOINT, {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${MISTRAL_API_KEY}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(sanitizedBody),
    });

    if (!mistralResponse.ok) {
      console.error("Mistral API error:", mistralResponse.status);
      await supabase.rpc("refund_credits", {
        p_user_id: user.id,
        p_amount_cents: PRE_DEDUCT_CENTS,
      });
      return new Response(
        JSON.stringify({ error: "Model inference failed" }),
        { status: 502, headers: { ...corsHeaders, "Content-Type": "application/json" } },
      );
    }

    const data = await mistralResponse.json();

    // 5. Reconcile actual cost
    const usage = data.usage ?? {};
    const tokensIn = usage.prompt_tokens ?? 0;
    const tokensOut = usage.completion_tokens ?? 0;
    const actualCost = Math.max(1, Math.ceil((tokensIn + tokensOut) / 1000));

    const difference = PRE_DEDUCT_CENTS - actualCost;
    if (difference > 0) {
      await supabase.rpc("refund_credits", {
        p_user_id: user.id,
        p_amount_cents: difference,
      });
    } else if (difference < 0) {
      await supabase.rpc("deduct_credits", {
        p_user_id: user.id,
        p_cost_cents: -difference,
      });
    }

    // 6. Log usage (best-effort)
    try {
      await supabase.from("usage_log").insert({
        user_id: user.id,
        endpoint: "chat",
        tokens_in: tokensIn,
        tokens_out: tokensOut,
        cost_cents: actualCost,
      });
    } catch (err) {
      console.error("Usage logging failed:", err);
    }

    return new Response(JSON.stringify(data), {
      status: 200,
      headers: { ...corsHeaders, "Content-Type": "application/json" },
    });
  } catch (err) {
    console.error("Chat completions proxy error:", err);
    return new Response(
      JSON.stringify({ error: "Internal proxy error" }),
      { status: 500, headers: { ...corsHeaders, "Content-Type": "application/json" } },
    );
  }
});
