import {
  Check,
  Download,
  LoaderCircle,
  Play,
  X,
  AlertCircle,
  Clock3,
} from "lucide-react";
import type { Job } from "./api";

const labels = {
  queued: "En cola",
  running: "Generando",
  done: "Listo",
  error: "No se pudo generar",
  cancelled: "Cancelado",
};

export function JobCard({
  job,
  onCancel,
}: {
  job: Job;
  onCancel: (id: string) => void;
}) {
  const active = job.status === "queued" || job.status === "running";
  return (
    <article
      className={`job-card ${job.status}`}
      data-testid={`job-${job.kind}`}
    >
      <div className="job-heading">
        <span className={`job-icon ${active ? "active" : ""}`}>
          {active ? (
            <LoaderCircle size={19} className="spin" />
          ) : job.status === "done" ? (
            <Check size={19} />
          ) : job.status === "error" ? (
            <AlertCircle size={19} />
          ) : (
            <X size={19} />
          )}
        </span>
        <div>
          <h3>
            {job.kind === "preview" ? "Ejemplo de voz" : `Narración completa · ${job.language === "en" ? "Inglés" : job.language === "ru" ? "Ruso" : "Español"}`}
          </h3>
          {job.indicator && <code className="job-indicator">{job.indicator}</code>}
          <span className="secondary">
            {labels[job.status]}
            {job.duration ? ` · ${job.duration.toFixed(1)} s` : ""}
          </span>
        </div>
        {active && (
          <button
            className="icon-button cancel"
            aria-label="Cancelar generación"
            onClick={() => onCancel(job.id)}
          >
            <X size={18} />
          </button>
        )}
      </div>
      {job.status === "queued" && (
        <p className="job-note">
          <Clock3 size={14} /> Posición {job.queue_position}. Tu audio se
          generará por turno.
        </p>
      )}
      {job.status === "running" && (
        <>
          <progress
            value={job.progress}
            max={job.total || 1}
            aria-label="Progreso de generación"
          />
          <p className="job-note">
            Fragmento {job.progress} de {job.total || "…"}. Puedes seguir aquí
            mientras se genera.
          </p>
          {job.text_verification === "checking" && <p className="job-note">Comprobando palabras con transcripción local; puede reintentar fragmentos.</p>}
        </>
      )}
      {job.status === "done" && (
        <>
          {job.text_verification === "matched_asr" && <p className="job-note">Texto coincidente en comprobación automática · {job.verification_retries || 0} reintentos. Revisa la pronunciación al escuchar.</p>}
          {!!job.verification_events && <p className="job-note">{job.verification_events} fragmentos de sonidos sin palabras: su interpretación no se comprueba con transcripción.</p>}
          {job.generation_seconds !== undefined && (
            <p className="job-note">
              Generado en {job.generation_seconds.toFixed(1)} s · {job.engine_profile === "background" ? "Segundo plano experimental" : "Modo habitual"}
            </p>
          )}
          <audio
            controls
            preload="metadata"
            src={`/studio-api/jobs/${job.id}/audio`}
            aria-label={
              job.kind === "preview"
                ? "Escuchar muestra generada"
                : "Escuchar narración completa"
            }
          />
          <a
            className="download"
            href={`/studio-api/jobs/${job.id}/audio?download=1`}
            download
          >
            <Download size={16} /> Descargar WAV <span>Sin compresión</span>
          </a>
        </>
      )}
      {job.error && <p className="error-text">{job.error}</p>}
      <details className="job-text">
        <summary>
          <Play size={12} /> Texto utilizado
        </summary>
        <p>{job.text}</p>
        {job.kind === "preview" && (
          <small>
            La muestra usa hasta 30 palabras y termina con «Esto es un ejemplo».
          </small>
        )}
      </details>
    </article>
  );
}
