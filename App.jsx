import { useEffect, useMemo, useState } from "react";

// The backend URL. The frontend only ever talks to this backend endpoint,
// never to CoinGecko directly.
const API_URL = "http://localhost:8000/api/projects";

function formatUsd(value) {
  if (value === null || value === undefined) return "-";
  return value.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  });
}

export default function App() {
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Extra filters/sorting done client-side on top of the backend's list.
  const [search, setSearch] = useState("");
  const [maxFdv, setMaxFdv] = useState("");
  const [sortBy, setSortBy] = useState("market_cap");
  const [sortDir, setSortDir] = useState("desc");

  useEffect(() => {
    let cancelled = false;

    async function loadProjects() {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(API_URL);
        if (!res.ok) {
          throw new Error(`Backend responded with status ${res.status}`);
        }
        const data = await res.json();
        if (!cancelled) {
          setProjects(data.results || []);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || "Failed to load projects");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadProjects();
    return () => {
      cancelled = true;
    };
  }, []);

  const visibleProjects = useMemo(() => {
    let list = [...projects];

    if (search.trim()) {
      const q = search.trim().toLowerCase();
      list = list.filter(
        (p) =>
          p.name?.toLowerCase().includes(q) ||
          p.symbol?.toLowerCase().includes(q)
      );
    }

    if (maxFdv !== "" && !Number.isNaN(Number(maxFdv))) {
      const limit = Number(maxFdv);
      list = list.filter(
        (p) => p.fully_diluted_valuation !== null && p.fully_diluted_valuation <= limit
      );
    }

    list.sort((a, b) => {
      const av = a[sortBy] ?? 0;
      const bv = b[sortBy] ?? 0;
      return sortDir === "asc" ? av - bv : bv - av;
    });

    return list;
  }, [projects, search, maxFdv, sortBy, sortDir]);

  return (
    <div className="page">
      <header>
        <h1>Crypto Project Filter</h1>
        <p className="subtitle">
          Projects pulled from your backend (which pre-filters CoinGecko data
          by mcap, preview listing, supply, FDV, volume and TVL).
        </p>
      </header>

      <section className="controls">
        <input
          type="text"
          placeholder="Search by name or symbol (e.g. eth)"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />

        <input
          type="number"
          placeholder="Max FDV (USD)"
          value={maxFdv}
          onChange={(e) => setMaxFdv(e.target.value)}
          min="0"
        />

        <select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
          <option value="market_cap">Sort: Market Cap</option>
          <option value="total_volume">Sort: 24h Volume</option>
        </select>

        <button
          className="dir-toggle"
          onClick={() => setSortDir((d) => (d === "asc" ? "desc" : "asc"))}
          title="Toggle sort direction"
        >
          {sortDir === "asc" ? "▲ Asc" : "▼ Desc"}
        </button>
      </section>

      {loading && <p className="status">Loading projects…</p>}
      {error && (
        <p className="status error">
          Could not load data: {error}. Is the backend running on{" "}
          <code>{API_URL}</code>?
        </p>
      )}

      {!loading && !error && (
        <>
          <p className="count">{visibleProjects.length} project(s) shown</p>
          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Price</th>
                  <th>Market Cap</th>
                  <th>FDV</th>
                  <th>24h Volume</th>
                  <th>TVL</th>
                </tr>
              </thead>
              <tbody>
                {visibleProjects.map((p) => (
                  <tr key={p.id}>
                    <td className="project-cell">
                      {p.image && <img src={p.image} alt={p.name} />}
                      <span>
                        {p.name} <span className="symbol">{p.symbol?.toUpperCase()}</span>
                      </span>
                    </td>
                    <td>{formatUsd(p.current_price)}</td>
                    <td>{formatUsd(p.market_cap)}</td>
                    <td>{formatUsd(p.fully_diluted_valuation)}</td>
                    <td>{formatUsd(p.total_volume)}</td>
                    <td>{formatUsd(p.tvl_usd)}</td>
                  </tr>
                ))}
                {visibleProjects.length === 0 && (
                  <tr>
                    <td colSpan={6} className="empty">
                      No projects match the current filters.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
