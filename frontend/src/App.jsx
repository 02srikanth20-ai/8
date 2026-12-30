import { useEffect, useState } from "react";
import { api } from "./api/endpoints.js";
import { token } from "./api/client.js";
import "./styles.css";

const values = (e) => Object.fromEntries(new FormData(e.target));

function Auth({ onDone }) {
  const [isNew, setNew] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    const body = values(e);
    if (body.age) body.age = Number(body.age);
    setBusy(true);
    setError("");
    try {
      await (isNew ? api.register(body) : api.login(body));
      onDone();
    } catch (err) {
      setError(err.message);
    }
    setBusy(false);
  };
  return (
    <form className="card narrow" onSubmit={submit}>
      <h2>{isNew ? "Create your account" : "Log in"}</h2>
      {isNew && (
        <>
          <input name="name" placeholder="Full name" required minLength="2" />
          <input name="age" type="number" placeholder="Age (18+)" required min="18" max="100" />
          <input name="college" placeholder="College" required minLength="2" />
        </>
      )}
      <input name="email" type="email" placeholder="Email" required />
      <input name="password" type="password" placeholder="Password (8+ characters)" required minLength="8" />
      <button disabled={busy}>{busy ? "Please wait…" : isNew ? "Sign up" : "Log in"}</button>
      <p className="error">{error}</p>
      <button type="button" className="link" onClick={() => setNew(!isNew)}>
        {isNew ? "I already have an account" : "Create a new account"}
      </button>
    </form>
  );
}

const People = ({ list }) =>
  list.length === 0 ? (
    <p>No one to show yet.</p>
  ) : (
    <ul>
      {list.map((p) => (
        <li key={p.id}>
          <span><b>{p.name}</b>, {p.age}<small>{p.college}</small></span>
          <em>{p.distance_km === null ? "Add your location" : `within ${p.distance_km} km`}</em>
        </li>
      ))}
    </ul>
  );

export default function App() {
  const [data, setData] = useState(null);
  const [found, setFound] = useState(null);
  const [message, setMessage] = useState("");
  const [loggedIn, setLoggedIn] = useState(Boolean(token.get()));

  const run = async (action, done = "") => {
    setMessage("Working…");
    try {
      await action();
      setMessage(done);
    } catch (err) {
      setMessage(err.message);
      if (err.status === 401) setLoggedIn(false);
    }
  };
  const load = async () => {
    setData(await api.getDashboard());
    setFound(null);
  };
  useEffect(() => {
    if (loggedIn) run(load);
  }, [loggedIn]);

  if (!loggedIn) return <main><h1>Friend Distance Tracker</h1><Auth onDone={() => setLoggedIn(true)} /></main>;
  if (!data) return <main><h1>Friend Distance Tracker</h1><p>{message}</p></main>;
  const { me } = data;

  const locate = () => {
    setMessage("Finding your location…");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => run(async () => { await api.updateLocation(coords); await load(); }, "Location saved."),
      () => setMessage("Allow location access in your browser, then try again."),
    );
  };
  const search = (e) => {
    e.preventDefault();
    run(async () => setFound(await api.getUsers(values(e))));
  };
  const save = (e) => {
    e.preventDefault();
    const body = values(e);
    run(async () => { await api.updateMe({ ...body, age: Number(body.age) }); await load(); }, "Profile saved.");
  };
  const leave = async () => {
    await api.logout().catch(() => {});
    setData(null);
    setLoggedIn(false);
  };

  return (
    <main>
      <header><h1>Friend Distance Tracker</h1><button onClick={leave}>Log out</button></header>
      <p role="status">{message}</p>
      <section className="card">
        <h2>Hello, {me.name}</h2>
        <p>Sharing is <b>{me.sharing ? "on" : "off"}</b>. Location is <b>{me.has_location ? "saved" : "not saved"}</b>.</p>
        <p><small>While sharing is on, signed-in users see your name, age, college and approximate distance.</small></p>
        <button onClick={locate}>Update my location</button>
        <button onClick={() => run(async () => { await api.setSharing(!me.sharing); await load(); })}>
          Turn sharing {me.sharing ? "off" : "on"}
        </button>
        {me.has_location && (
          <button onClick={() => run(async () => { await api.deleteLocation(); await load(); }, "Location removed.")}>
            Remove location
          </button>
        )}
      </section>
      <section className="card">
        <h2>Nearest people ({data.sharing_users} sharing)</h2>
        <People list={data.nearest} />
      </section>
      <section className="card">
        <h2>Search</h2>
        <form onSubmit={search}>
          <input name="q" placeholder="Name" />
          <input name="college" placeholder="College" />
          <input name="minAge" type="number" placeholder="Min age" />
          <input name="maxAge" type="number" placeholder="Max age" />
          <input name="maxKm" type="number" placeholder="Max km" />
          <button>Search</button>
        </form>
        {found && <People list={found} />}
      </section>
      <section className="card">
        <h2>My profile</h2>
        <form onSubmit={save}>
          <input name="name" defaultValue={me.name} required />
          <input name="age" type="number" defaultValue={me.age} required min="18" />
          <input name="college" defaultValue={me.college} required />
          <button>Save</button>
        </form>
        <button className="link" onClick={() => window.confirm("Delete your account for good?") &&
          run(async () => { await api.deleteMe(); setData(null); setLoggedIn(false); })}>
          Delete my account
        </button>
      </section>
    </main>
  );
}
