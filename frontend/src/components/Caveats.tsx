import './Caveats.css'

export function Caveats({ items }: { items: string[] }) {
  if (!items.length) return null
  return (
    <section className="caveats">
      <h3>Caveats</h3>
      <ul>
        {items.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
    </section>
  )
}
