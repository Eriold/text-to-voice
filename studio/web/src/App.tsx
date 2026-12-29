import { useEffect, useRef, useState } from "react";
import { EmotionPicker } from "./EmotionPicker";
import {
  AudioLines,
  ArrowRight,
  Check,
  Clock3,
  FileAudio,
  Headphones,
  KeyRound,
  LoaderCircle,
  LogOut,
  Mic2,
  Plus,
  Radio,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import {
  api,
  post,
  errorMessage,
  type Job,
  type Voice,
  type Estimate,
} from "./api";
import { JobCard } from "./JobCard";

function Brand() {
  return (
    <div className="brand">
      <span className="brand-mark">
        <AudioLines size={24} />
      </span>
      <span>
        fish<span className="brand-light">speech</span>
        <small>ESTUDIO DE VOZ</small>
      </span>
    </div>
  );
}
function Wave() {
  return (
    <div className="wave" aria-hidden="true">
      {[
        12, 25, 39, 19, 56, 74, 42, 95, 68, 45, 81, 100, 64, 40, 70, 48, 30, 57,
        23, 15,
      ].map((h, i) => (
        <i key={i} style={{ height: `${h}%` }} />
      ))}
    </div>
  );
}

function Login({ onLogin }: { onLogin: () => void }) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <main className="login-layout">
      <div className="login-art">
        <Brand />
        <div>
          <span className="eyebrow">TU TEXTO. TU VOZ.</span>
          <h1>
            Las historias
            <br />
            empiezan
            <br />
            <em>al escucharlas.</em>
          </h1>
          <Wave />
          <p>
            Prueba una voz, encuentra el tono
            <br />y convierte tus palabras en audio.
          </p>
        </div>
        <span className="secondary">Fish Speech · Estudio local</span>
      </div>
      <section className="login-panel">
        <div className="login-form">
          <span className="badge">
            <KeyRound size={14} /> Acceso privado
          </span>
          <h2>Entra al estudio</h2>
          <p className="muted">
            Usa la clave que te compartió la persona que aloja el estudio.
          </p>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              setError("");
              try {
                await post("/login", { password });
                onLogin();
              } catch (e) {
                setError(errorMessage(e));
              } finally {
                setBusy(false);
              }
            }}
          >
            <label htmlFor="password">Clave de acceso</label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoFocus
            />
            {error && (
              <p className="error-text" role="alert">
                {error}
              </p>
            )}
            <button className="primary" disabled={busy || !password}>
              {busy ? (
                <LoaderCircle className="spin" size={18} />
              ) : (
                <ArrowRight size={18} />
              )}{" "}
              Entrar al estudio
            </button>
          </form>
          <p className="login-note">
            <Headphones size={16} /> Escucha una muestra antes de generar tu
            narración.
          </p>
        </div>
      </section>
    </main>
  );
}

function AddVoice({
  existing,
  onAdded,
  onClose,
}: {
  existing?: Voice & { text: string };
  onAdded: (voice: Voice) => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(existing?.name || "");
  const [text, setText] = useState(existing?.text || "");
  const [audio, setAudio] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <form
      className="voice-form"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!audio && !existing) return;
        if (audio && audio.size > 10 * 1024 * 1024) {
          setError("El audio debe pesar como máximo 10 MB.");
          return;
        }
        setBusy(true);
        setError("");
        const form = new FormData();
        if (audio) form.append("audio", audio);
        form.append("name", name);
        form.append("text", text);
        try {
          onAdded(await api<Voice>(existing ? `/voices/${encodeURIComponent(existing.id)}` : "/voices", { method: existing ? "PUT" : "POST", body: form }));
        } catch (e) {
          setError(errorMessage(e));
        } finally {
          setBusy(false);
        }
      }}
    >
      <div className="section-heading">
        <h3>{existing ? "Editar voz compartida" : "Nueva voz"}</h3>
        <button
          type="button"
          className="icon-button"
          aria-label="Cerrar formulario de voz"
          onClick={onClose}
        >
          <X size={17} />
        </button>
      </div>
      <label htmlFor="voice-name">Nombre de la voz</label>
      <input
        id="voice-name"
        required
        maxLength={80}
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder="Por ejemplo, mi voz"
      />
      <label htmlFor="voice-audio">Audio de referencia</label>
      <input
        id="voice-audio"
        type="file"
        accept=".wav,.mp3,.flac,.ogg"
        required={!existing}
        onChange={(e) => setAudio(e.target.files?.[0] || null)}
      />
      <small>De 1 a 60 segundos · Máximo 10 MB{existing && " · Opcional: conserva el audio actual"}</small>
      <label htmlFor="voice-text">Transcripción del audio</label>
      <textarea
        id="voice-text"
        required
        maxLength={4000}
        rows={3}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Escribe exactamente lo que dice la referencia."
      />
      <small>Usa una grabación clara, con una sola voz.</small>
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      <button
        className="secondary-button full-width"
        disabled={busy || !name.trim() || !text.trim() || (!audio && !existing)}
      >
        {busy ? (
          <LoaderCircle className="spin" size={16} />
        ) : (
          <Upload size={16} />
        )}{" "}
        Guardar voz
      </button>
    </form>
  );
}

function Studio({ onLogout }: { onLogout: () => void }) {
  const narrationRef = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState(
    () => sessionStorage.getItem("studio:text") || "",
  );
  const [secondText, setSecondText] = useState(
    () => sessionStorage.getItem("studio:text:secondary") || sessionStorage.getItem("studio:text:en") || "",
  );
  const [secondLanguage, setSecondLanguage] = useState<"en" | "ru">("en");
  const [voices, setVoices] = useState<Voice[]>([]);
  const [editingVoice, setEditingVoice] = useState<(Voice & { text: string }) | null>(null);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [voice, setVoice] = useState("");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [online, setOnline] = useState<boolean | null>(null);
  const [profile, setProfile] = useState("standard");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [connectionLost, setConnectionLost] = useState(false);
  const preview = jobs.find(
    (j) =>
      j.kind === "preview" &&
      j.status === "done" &&
      j.voice_id === voice &&
      j.text === text.trim(),
  );
  const active = jobs.filter((j) =>
    ["queued", "running"].includes(j.status),
  ).length;
  const count = text.trim() ? text.trim().split(/\s+/).length : 0;
  const seconds = estimate?.seconds ?? count * 0.4;
  const canGenerate =
    !!text.trim() && !!voice && !busy && active < 2 && online === true;

  useEffect(() => {
    let mounted = true;
    const refreshVoices = () => api<Voice[]>("/voices")
      .then((v) => {
        if (mounted) {
          setVoices(v);
          setVoice(current => v.some(item => item.id === current) ? current : v[0]?.id || "");
        }
      })
      .catch((e) => mounted && setError(errorMessage(e)));
    refreshVoices();
    const voicePoll = setInterval(refreshVoices, 5000);
    const refresh = () =>
      api<Job[]>("/jobs")
        .then((j) => {
          if (mounted) {
            setJobs(j);
            setConnectionLost(false);
          }
        })
        .catch(() => mounted && setConnectionLost(true));
    const health = () =>
      api<{ online: boolean; profile?: string }>("/health")
        .then((r) => { if (mounted) { setOnline(r.online); setProfile(r.profile || "standard"); } })
        .catch(() => mounted && setOnline(false));
    refresh();
    health();
    const poll = setInterval(refresh, 1500);
    const heartbeat = setInterval(health, 10000);
    return () => {
      mounted = false;
      clearInterval(voicePoll);
      clearInterval(poll);
      clearInterval(heartbeat);
    };
  }, []);

  useEffect(() => {
    sessionStorage.setItem("studio:text", text);
    setEstimate(null);
    const controller = new AbortController();
    const timeout = setTimeout(() => {
      api<Estimate>("/estimate", {
        method: "POST",
        body: JSON.stringify({
          text,
          voice_id: voice,
          preview_id: preview?.id,
        }),
        signal: controller.signal,
      })
        .then(setEstimate)
        .catch(() => {});
    }, 250);
    return () => {
      clearTimeout(timeout);
      controller.abort();
    };
  }, [text, voice, preview?.id]);

  useEffect(() => {
    sessionStorage.setItem("studio:text:secondary", secondText);
  }, [secondText]);

  async function generate(kind: Job["kind"], content = text, language: "es" | "en" | "ru" = "es") {
    setBusy(true);
    setError("");
    try {
      const job = await post<Job>("/jobs", { text: content, voice_id: voice, kind, language });
      setJobs((j) => [job, ...j]);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  function insertEmotion(tag: string) {
    const editor = narrationRef.current;
    const start = editor?.selectionStart ?? text.length;
    const before = text.slice(0, start);
    const after = text.slice(start);
    const inserted = `${before && !/\s$/.test(before) ? " " : ""}(${tag})${/^\s/.test(after) ? "" : " "}`;
    if (text.length + inserted.length > 20000) {
      setError("No queda espacio para esa etiqueta: el límite es de 20.000 caracteres.");
      return;
    }
    setText(before + inserted + after);
    requestAnimationFrame(() => {
      editor?.focus();
      editor?.setSelectionRange(start + inserted.length, start + inserted.length);
    });
  }
  async function cancel(id: string) {
    try {
      const job = await api<Job>(`/jobs/${id}`, { method: "DELETE" });
      setJobs((list) => list.map((j) => (j.id === id ? job : j)));
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <Brand />
        <div className="header-right">
          <span className={`connection ${online ? "connected" : ""}`}>
            <i />
            {online === null
              ? "Conectando…"
              : online
                ? (profile === "background" ? "Segundo plano experimental" : "Motor disponible")
                : "Motor desconectado"}
          </span>
          <button
            className="icon-button"
            title="Cerrar sesión"
            aria-label="Cerrar sesión"
            onClick={async () => {
              try {
                await post("/logout", {});
                sessionStorage.removeItem("studio:text");
                sessionStorage.removeItem("studio:text:en");
                sessionStorage.removeItem("studio:text:secondary");
                onLogout();
              } catch (e) {
                setError(errorMessage(e));
              }
            }}
          >
            <LogOut size={18} />
          </button>
        </div>
      </header>
      <main className="workspace">
        <div className="intro">
          <div>
            <span className="eyebrow">DE TEXTO A AUDIO</span>
            <h1>
              Dale voz a tus palabras<span>.</span>
            </h1>
            <p>Elige una voz, escucha una muestra y crea tu narración.</p>
          </div>
          <span className="format-badge">
            <FileAudio size={16} /> WAV · Alta calidad
          </span>
        </div>
        {online === false && (
          <div className="notice" role="status">
            <Radio size={18} />
            <span>
              El motor de voz está desconectado. Puedes preparar tu texto; la
              generación estará disponible cuando se encienda.
            </span>
          </div>
        )}
        {connectionLost && (
          <div className="notice" role="status">
            Se perdió la conexión con el estudio. Intentando reconectar…
          </div>
        )}
        {error && (
          <div className="notice error" role="alert">
            <span>{error}</span>
            <button
              className="icon-button"
              aria-label="Cerrar aviso"
              onClick={() => setError("")}
            >
              <X size={16} />
            </button>
          </div>
        )}
        <div className="studio-grid">
          <section className="editor panel">
            <div className="panel-heading">
              <span className="step">01</span>
              <h2>Tu texto</h2>
              <span className="pill">ESCRIBE O PEGA</span>
            </div>
            <label className="sr-only" htmlFor="narration">
              Texto para narrar
            </label>
            <textarea
              id="narration"
              ref={narrationRef}
              className="narration"
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={20000}
              placeholder={
                "Toda buena historia merece una voz.\n\nPega aquí el texto que quieres convertir en audio…"
              }
            />
            <div className="editor-footer">
              <span>{estimate?.words ?? count} palabras</span>
              <span>
                {text.length.toLocaleString("es")} / 20.000 caracteres
              </span>
            </div>
            <EmotionPicker onInsert={insertEmotion} />
            <div className="alternate-language">
              <div className="panel-heading">
                <h2>Segundo idioma</h2>
                <select
                  className="language-select"
                  aria-label="Idioma del segundo audio"
                  value={secondLanguage}
                  onChange={(e) => setSecondLanguage(e.target.value as "en" | "ru")}
                >
                  <option value="en">Inglés</option>
                  <option value="ru">Ruso</option>
                </select>
              </div>
              <label className="sr-only" htmlFor="narration-secondary">Texto para el segundo idioma</label>
              <textarea
                id="narration-secondary"
                className="narration"
                value={secondText}
                onChange={(e) => setSecondText(e.target.value)}
                maxLength={20000}
                placeholder="Pega aquí tu traducción revisada para generar una narración aparte…"
              />
              <div className="editor-footer">
                <span>{secondText.trim() ? secondText.trim().split(/\s+/).length : 0} palabras</span>
                <span>{secondText.length.toLocaleString("es")} / 20.000 caracteres</span>
              </div>
            </div>
            <div className="estimate">
              <div className="estimate-icon">
                <Clock3 size={22} />
              </div>
              <div>
                <span className="secondary">Duración estimada del audio</span>
                <div className="estimate-value" data-testid="estimate">
                  {Math.round(seconds)} <span>s</span>
                  {seconds >= 60 && (
                    <small>
                      ≈ {Math.floor(seconds / 60)} min{" "}
                      {Math.round(seconds % 60)} s
                    </small>
                  )}
                </div>
              </div>
              <div className="estimate-caption">
                {estimate?.calibrated ? (
                  <>
                    <Check size={13} /> Ajustada con tu muestra
                  </>
                ) : (
                  "Se ajustará con tu muestra"
                )}
                <small>
                  {seconds > 0
                    ? `Entre ${Math.round(estimate?.lower_seconds ?? seconds * 0.75)} y ${Math.round(estimate?.upper_seconds ?? seconds * 1.3)} s aprox.`
                    : "La voz y las pausas pueden variar."}
                </small>
              </div>
            </div>
          </section>
          <aside className="voice-panel panel">
            <div className="panel-heading">
              <span className="step">02</span>
              <h2>Tu voz</h2>
              <Mic2 size={18} className="muted-icon" />
            </div>
            <label htmlFor="voice">Voz de referencia</label>
            <select
              id="voice"
              value={voice}
              onChange={(e) => setVoice(e.target.value)}
            >
              {!voices.length && (
                <option value="">Añade una voz para empezar</option>
              )}
              {voices.map((v) => (
                <option value={v.id} key={v.id}>
                  {v.name}

                </option>
              ))}
            </select>
            <div className="voice-visual">
              <Wave />
              <span>
                {voices.find((v) => v.id === voice)?.name || "Tu próxima voz"}
              </span>
              <small>
                Referencia compartida y permanente
              </small>
            </div>
            <button
              className="secondary-button full-width"
              onClick={() => { setEditingVoice(null); setAdding(!adding); }}
            >
              <Plus size={17} /> Añadir voz
            </button>
            <div className="generation-actions">
              <button className="secondary-button" disabled={!voice || voiceBusy} onClick={async () => {
                setVoiceBusy(true);
                try { setEditingVoice(await api<Voice & { text: string }>(`/voices/${encodeURIComponent(voice)}`)); setAdding(true); }
                catch (e) { setError(errorMessage(e)); }
                finally { setVoiceBusy(false); }
              }}>Editar voz</button>
              <button className="secondary-button" disabled={!voice || voiceBusy} onClick={async () => {
                if (!window.confirm(`¿Borrar "${voices.find(v => v.id === voice)?.name}" para todos? Los audios terminados se conservarán.`)) return;
                setVoiceBusy(true);
                try {
                  await api(`/voices/${encodeURIComponent(voice)}`, { method: "DELETE" });
                  setVoices(list => list.filter(v => v.id !== voice)); setVoice(""); setAdding(false); setEditingVoice(null);
                } catch (e) { setError(errorMessage(e)); }
                finally { setVoiceBusy(false); }
              }}>Borrar voz</button>
            </div>
            {adding && (
              <AddVoice
                key={editingVoice?.id || "new"}
                existing={editingVoice || undefined}
                onClose={() => { setAdding(false); setEditingVoice(null); }}
                onAdded={(v) => {
                  setVoices((list) => [...list.filter(item => item.id !== v.id), v]);
                  setVoice(v.id);
                  setAdding(false);
                }}
              />
            )}
            <p className="voice-note">
              Biblioteca compartida: todos pueden crear, editar y borrar voces.
              Las referencias se conservan hasta que alguien las borre.
            </p>
          </aside>
          <section className="generate-panel panel">
            <div className="generation-copy">
              <span className="step">03</span>
              <div>
                <h2>Primero, escúchalo</h2>
                <p>
                  La muestra lee hasta 30 palabras y termina con «Esto es un
                  ejemplo».
                </p>
              </div>
            </div>
            <div className="generation-actions">
              <button
                className="secondary-button"
                disabled={!canGenerate}
                onClick={() => generate("preview")}
              >
                <Headphones size={18} /> Escuchar ejemplo
              </button>
              <button
                className="primary"
                disabled={!canGenerate}
                onClick={() => generate("full")}
              >
                {busy ? (
                  <LoaderCircle size={18} className="spin" />
                ) : (
                  <Sparkles size={18} />
                )}{" "}
                Generar audio completo <ArrowRight size={17} />
              </button>
              <button
                className="secondary-button"
                disabled={!secondText.trim() || !voice || busy || active >= 2 || online !== true}
                onClick={() => generate("full", secondText, secondLanguage)}
              >
                <Sparkles size={18} /> Generar audio en {secondLanguage === "en" ? "inglés" : "ruso"}
              </button>
            </div>
            <small className="generation-note">
              {active >= 2
                ? "Ya tienes dos audios en proceso. Espera a que termine uno."
                : "El audio completo incluye todo tu texto, sin la frase de ejemplo."}
            </small>
          </section>
        </div>
        <section className="results">
          <div className="section-heading">
            <h2>
              Tus audios <span>{jobs.length.toString().padStart(2, "0")}</span>
            </h2>
            <span className="secondary">Disponibles durante 7 días</span>
          </div>
          {jobs.length ? (
            <div className="results-grid">
              {jobs.map((j) => (
                <JobCard key={j.id} job={j} onCancel={cancel} />
              ))}
            </div>
          ) : (
            <div className="empty-results">
              <span>
                <Headphones size={25} />
              </span>
              <div>
                <h3>Aquí empieza a sonar tu texto</h3>
                <p>
                  Tu muestra y tus audios aparecerán aquí, listos para escuchar
                  y descargar.
                </p>
              </div>
            </div>
          )}
        </section>
        <footer>
          Hecho con Fish Speech{" "}
          <span>Una generación a la vez · Tu texto, a tu ritmo</span>
        </footer>
      </main>
    </div>
  );
}

export default function App() {
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);
  useEffect(() => {
    api("/session")
      .then(() => setAuthenticated(true))
      .catch(() => setAuthenticated(false));
    const logout = () => setAuthenticated(false);
    window.addEventListener("studio:unauthorized", logout);
    return () => window.removeEventListener("studio:unauthorized", logout);
  }, []);
  if (authenticated === null)
    return (
      <main className="loading">
        <AudioLines size={32} />
        <p>Abriendo el estudio…</p>
      </main>
    );
  return authenticated ? (
    <Studio onLogout={() => setAuthenticated(false)} />
  ) : (
    <Login onLogin={() => setAuthenticated(true)} />
  );
}
