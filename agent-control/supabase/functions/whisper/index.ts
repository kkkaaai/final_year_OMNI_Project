// OMNI GTM: Whisper Transcription Proxy
// Deducts credits atomically, forwards audio to OpenAI Whisper, logs usage

import { authenticateRequest } from "../_shared/auth.ts";
import { corsHeaders } from "../_shared/cors.ts";
import { requireEnv } from "../_shared/env.ts";

const OPENAI_API_KEY = requireEnv("OPENAI_API_KEY");

const MAX_AUDIO_BYTES = 25 * 1024 * 1024; // 25MB (OpenAI's limit)
const MAX_ESTIMATED_MINUTES = 30;
// Rough estimate: ~16KB/s for 16-bit mono WAV at 16kHz.
// Compressed formats (MP3, M4A) will overestimate duration — acceptable for billing.
const WAV_BYTES_PER_SECOND = 16_000;
const COST_PER_MINUTE_CENTS = 1;

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }

  try {
    // 1. Reject oversized uploads before reading body
    const contentLength = parseInt(req.headers.get("content-length") ?? "0", 10);
    if (contentLength > MAX_AUDIO_BYTES) {
      return new Response(
        JSON.stringify({ error: "Audio file too large", max_bytes: MAX_AUDIO_BYTES }),
        { status: 413, headers: { ...corsHeaders, "Content-Type": "application/json" } },
      );
    }

    // 2. Authenticate
    const authResult = await authenticateRequest(req);
    if (authResult instanceof Response) return authResult;
    const { user, supabase } = authResult;

    // 3. Parse form data and estimate cost
    const formData = await req.formData();
    const audioFile = formData.get("file") as File | null;

    if (!audioFile) {
      return new Response(
        JSON.stringify({ error: "No audio file provided" }),
        { status: 400, headers: { ...corsHeaders, "Content-Type": "application/json" } },
      );
    }

    if (audioFile.size > MAX_AUDIO_BYTES) {
      return new Response(
        JSON.stringify({ error: "Audio file too large", max_bytes: MAX_AUDIO_BYTES }),
        { status: 413, headers: { ...corsHeaders, "Content-Type": "application/json" } },
      );
    }

    const estimatedMinutes = Math.min(
      MAX_ESTIMATED_MINUTES,
      Math.max(0.1, audioFile.size / WAV_BYTES_PER_SECOND / 60),
    );
    const costCents = Math.max(1, Math.ceil(estimatedMinutes * COST_PER_MINUTE_CENTS));

    // 4. Deduct credits atomically BEFORE calling upstream
    const { data: deducted } = await supabase.rpc("deduct_credits", {
      p_user_id: user.id,
      p_cost_cents: costCents,
    });

    if (!deducted) {
      return new Response(
        JSON.stringify({ error: "Insufficient credits" }),
        { status: 402, headers: { ...corsHeaders, "Content-Type": "application/json" } },
      );
    }

    // 5. Forward to OpenAI Whisper
    if (!formData.get("model")) {
      formData.set("model", "whisper-1");
    }

    const whisperResponse = await fetch(
      "https://api.openai.com/v1/audio/transcriptions",
      {
        method: "POST",
        headers: { "Authorization": `Bearer ${OPENAI_API_KEY}` },
        body: formData,
      },
    );

    if (!whisperResponse.ok) {
      console.error("Whisper API error:", whisperResponse.status);
      await supabase.rpc("refund_credits", {
        p_user_id: user.id,
        p_amount_cents: costCents,
      });
      return new Response(
        JSON.stringify({ error: "Transcription failed" }),
        { status: 502, headers: { ...corsHeaders, "Content-Type": "application/json" } },
      );
    }

    const data = await whisperResponse.json();

    // 6. Log usage (best-effort)
    try {
      await supabase.from("usage_log").insert({
        user_id: user.id,
        endpoint: "whisper",
        tokens_in: 0,
        tokens_out: 0,
        cost_cents: costCents,
      });
    } catch (err) {
      console.error("Usage logging failed:", err);
    }

    return new Response(JSON.stringify(data), {
      status: 200,
      headers: { ...corsHeaders, "Content-Type": "application/json" },
    });
  } catch (err) {
    console.error("Whisper proxy error:", err);
    return new Response(
      JSON.stringify({ error: "Internal proxy error" }),
      { status: 500, headers: { ...corsHeaders, "Content-Type": "application/json" } },
    );
  }
});
