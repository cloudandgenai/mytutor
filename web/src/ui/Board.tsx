import { useEffect, useRef } from 'react';
import type { Drawing } from '../board';
import { Maths } from './Maths';

function Area({ item }: { item: Extract<Drawing, { type: 'area' }> }) {
  const shaded = new Set(item.shaded.map(([r, c]) => `${r},${c}`));
  return (
    <table className="area" aria-label="Area picture">
      <thead>
        <tr><td />{item.columns.map((c, i) => <th key={i} scope="col"><Maths latex={c} /></th>)}</tr>
      </thead>
      <tbody>
        {item.rows.map((row, r) => (
          <tr key={r}>
            <th scope="row"><Maths latex={row} /></th>
            {item.cells[r].map((cell, c) => (
              <td key={c} className={shaded.has(`${r},${c}`) ? 'shaded' : ''} style={{ animationDelay: `${(r * 2 + c) * 0.35}s` }}>
                <Maths latex={cell} />
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function Board({ items }: { items: Drawing[] }) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current!.scrollTop = end.current!.scrollHeight; }, [items]);
  return (
    <section className="board" aria-label="Diya's board" ref={end}>
      {items.map((item, i) =>
        item.type === 'area' ? <Area key={i} item={item} />
          : item.type === 'note' ? <blockquote key={i}>{item.text}</blockquote>
            : <p key={i} className={`written ${item.tone}`}><Maths latex={item.latex} /></p>)}
    </section>
  );
}
