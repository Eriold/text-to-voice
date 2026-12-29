import { useState } from "react";
import catalog from "../../emotions.json";

export function EmotionPicker({ onInsert }: { onInsert: (tag: string) => void }) {
  const [query, setQuery] = useState("");
  const normalize = (value: string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const search = normalize(query.trim());
  const groups = catalog.map(group => ({ ...group, items: group.items.filter(([tag, label]) => normalize(`${tag} ${label}`).includes(search)) }));
  return <details className="emotion-picker">
    <summary>Emociones y forma de hablar <span>{catalog.reduce((count, group) => count + group.items.length, 0)} etiquetas</span></summary>
    <p>Coloca el cursor y pulsa una etiqueta. El estilo continúa en esa línea; para cambiarlo, empieza otra línea. Un salto separa frases y una línea vacía añade una pausa mayor.</p>
    <label className="sr-only" htmlFor="emotion-search">Buscar emoción</label>
    <input id="emotion-search" type="search" placeholder="Buscar: susurrar, alegría, enojo…" value={query} onChange={event => setQuery(event.target.value)} />
    <div className="emotion-groups">
      {groups.filter(group => group.items.length > 0).map(group => <section key={group.name}>
        <h3>{group.name}</h3>
        <div className="emotion-buttons">{group.items.map(([tag, label]) => <button key={tag} type="button" title={`Insertar (${tag})`} onClick={() => onInsert(tag)}>{label}<small>({tag})</small></button>)}</div>
      </section>)}
      {!groups.some(group => group.items.length) && <p role="status">No hay etiquetas para esa búsqueda.</p>}
    </div>
    <p>Estas indicaciones orientan la voz; el resultado depende del modelo y la referencia. No fijan un volumen exacto. Los sonidos, como risas o suspiros, se insertan solo donde los escribes.</p>
  </details>;
}
