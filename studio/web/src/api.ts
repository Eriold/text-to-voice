export type Voice = { id: string; name: string; source: "local" | "uploaded" };
export type Job = {
  id: string;
  text: string;
  voice_id: string;
  kind: "preview" | "full";
  language?: "es" | "en" | "ru";
  indicator?: string;
  status: "queued" | "running" | "done" | "error" | "cancelled";
  progress: number;
  total: number;
  queue_position: number;
  duration: number | null;
  error: string | null;
  preview_content_seconds: number | null;
  created_at: number;
  generation_seconds?: number;
  engine_profile?: "standard" | "background";
  text_verification?: "checking" | "matched_asr" | "unconfirmed" | "not_requested";
  verification_retries?: number;
  verification_events?: number;
};
export type Estimate = {
  words: number;
  characters: number;
  seconds: number;
  lower_seconds: number;
  upper_seconds: number;
  calibrated: boolean;
};

export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(`/studio-api${path}`, {
    ...options,
    headers:
      options.body instanceof FormData
        ? options.headers
        : { "Content-Type": "application/json", ...options.headers },
  });
  if (!response.ok) {
    if (response.status === 401 && path !== "/login")
      window.dispatchEvent(new Event("studio:unauthorized"));
    const body = await response.json().catch(() => ({}));
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : `No se pudo completar la solicitud (${response.status}).`,
    );
  }
  return response.json();
}

export const post = <T>(path: string, body: unknown) =>
  api<T>(path, { method: "POST", body: JSON.stringify(body) });
export const errorMessage = (error: unknown) =>
  error instanceof Error
    ? error.message
    : "No se pudo conectar con el estudio.";
