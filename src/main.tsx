import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { invoke, isTauri } from "@tauri-apps/api/core";
import {
  Snowflake,
  CandyCane,
  LayoutGrid,
  Layers,
  Settings2,
  Blocks,
  Play,
  Square,
  Minus,
  X,
  Timer,
  BellRing,
  MapPin,
  ChevronRight,
  Pickaxe,
  Egg,
  Gift,
  Activity,
  CheckCircle2,
  Plus,
  Check,
  ShieldCheck,
} from "lucide-react";
import "@fontsource/inter/latin-500.css";
import "@fontsource/inter/latin-600.css";
import "@fontsource/sora/latin-700.css";
import "./style.css";
import logo from "./logo.svg";

const win = isTauri() ? getCurrentWindow() : null;
const nav = [LayoutGrid, Pickaxe, Egg, Blocks, Snowflake, Settings2];
const pages = [
  "Dashboard",
  "Farming",
  "Hatching",
  "Misc",
  "Christmas",
  "Settings",
];
const features = ["Farming", "Egg hatching", "Claim rewards"];
const icons = [Pickaxe, Egg, Gift];
const initial = {
  selected: 0,
  profiles: [
    { name: "Main profile", enabled: [true, false, true] },
    { name: "Hatch session", enabled: [false, true, false] },
  ],
  motion: true,
};
type Session = {
  running: boolean;
  message: string;
  events: string[];
  alerts: number;
  visits: number;
};
const idle: Session = {
  running: false,
  message: "",
  events: [],
  alerts: 0,
  visits: 0,
};
const format = (n: number) =>
  [Math.floor(n / 3600), Math.floor(n / 60) % 60, n % 60]
    .map((i) => String(i).padStart(2, "0"))
    .join(":");
function App() {
  const [prefs, set] = useState<typeof initial>(
    () =>
      JSON.parse(
        localStorage.getItem("psxc") ??
          localStorage.getItem("psxc-preview") ??
          localStorage.getItem("nexus-preview") ??
          "null",
      ) || initial,
  );
  const [page, go] = useState(0),
    [start, run] = useState(0),
    [seconds, tick] = useState(0),
    [name, type] = useState("");
  const [session, status] = useState<Session>(idle);
  const [busy, setBusy] = useState(false);
  const [expanded, expand] = useState(false);
  const active = prefs.profiles[prefs.selected];
  const events = session.events.length
    ? session.events
    : ["Ready for a Christmas session"];
  async function toggle() {
    if (!win || busy) return;
    setBusy(true);
    try {
      if (start) {
        await invoke("stop_farm");
      } else {
        await invoke("start_farm");
        tick(0);
        status({
          ...idle,
          running: true,
          message: "Switch to Roblox within 20 seconds",
        });
        run(Date.now());
        await win.minimize();
      }
    } catch (error) {
      await invoke("stop_farm").catch(() => {});
      status({ ...idle, message: String(error), events: [String(error)] });
      run(0);
    } finally {
      setBusy(false);
    }
  }
  const control = (
    <button
      disabled={!win || busy}
      className={start ? "stop" : "primary"}
      onClick={toggle}
    >
      {start ? (
        <>
          <Square fill="currentColor" /> Stop
        </>
      ) : (
        <>
          <Play fill="currentColor" /> Start
        </>
      )}
    </button>
  );
  useEffect(() => {
    localStorage.setItem("psxc", JSON.stringify(prefs));
  }, [prefs]);
  useEffect(() => {
    if (!start) return;
    let live = true;
    let pending = false;
    const id = setInterval(async () => {
      if (pending) return;
      pending = true;
      try {
        const value = await invoke<Session>("farm_status");
        if (!live) return;
        tick(Math.floor((Date.now() - start) / 1000));
        status(value);
        if (!value.running) {
          run(0);
          if (win && (await win.isMinimized())) await win.unminimize();
        }
      } catch (e) {
        await invoke("stop_farm").catch(() => {});
        run(0);
        status({ ...idle, message: String(e), events: [String(e)] });
      } finally {
        pending = false;
      }
    }, 300);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, [start]);
  function change(i: number) {
    const enabled = active.enabled.map((v, j) => (j === i ? !v : v));
    set({
      ...prefs,
      profiles: prefs.profiles.map((p, j) =>
        j === prefs.selected ? { ...p, enabled } : p,
      ),
    });

    tick(0);
  }
  const featureControl = (i: number) => {
    const Icon = icons[i];
    return (
      <div key={features[i]} className="feature">
        <Icon />
        {features[i]}
        <button
          disabled={!!start}
          aria-label={features[i]}
          role="switch"
          aria-checked={active.enabled[i]}
          onClick={() => change(i)}
        />
      </div>
    );
  };
  const history = (all: boolean) => (
    <section>
      <header>
        Activity{" "}
        <button className="link" onClick={() => expand(!all)}>
          {all ? "Show less" : "View all"} <ChevronRight />
        </button>
      </header>
      {events.slice(0, all ? 100 : 4).map((s, i) => (
        <div key={i} className="entry">
          <CheckCircle2 />
          {s}
        </div>
      ))}
    </section>
  );
  return (
    <div className={prefs.motion ? "app" : "app still"}>
      <aside>
        <strong>
          <img src={logo} alt="" />
          PSXC
        </strong>
        <small>WORKSPACE</small>
        {[4, 0, 1, 2, 3, 5].map((i) => {
          const s = pages[i];
          const Icon = nav[i];
          return (
            <button
              key={s}
              className={page === i ? "selected" : ""}
              aria-current={page === i ? "page" : undefined}
              onClick={() => go(i)}
            >
              <Icon />
              {s}
              {s === "Christmas" && <em aria-hidden="true">NEW</em>}
            </button>
          );
        })}
        <footer>
          <ShieldCheck /> PSXC &nbsp; v1.0
        </footer>
      </aside>
      <main>
        <div className="title" data-tauri-drag-region="">
          <span data-tauri-drag-region="">
            PSXC &nbsp; / &nbsp; Pet Simulator X
          </span>
          {win && (
            <>
              <button aria-label="Minimize" onClick={() => win.minimize()}>
                <Minus />
              </button>
              <button
                aria-label="Maximize"
                onClick={() => win.toggleMaximize()}
              >
                <Square />
              </button>
              <button aria-label="Close" onClick={() => win.close()}>
                <X />
              </button>
            </>
          )}
        </div>
        <article
          key={page}
          onPointerMove={(event) => {
            if (
              !prefs.motion ||
              window.matchMedia("(prefers-reduced-motion: reduce)").matches
            )
              return;
            const area = event.currentTarget.getBoundingClientRect();
            event.currentTarget.style.setProperty(
              "--light",
              Math.round(((event.clientX - area.left) * 100) / area.width) +
                "%",
            );
          }}
        >
          <h1>
            {pages[page]}
            <span className={start ? "badge on" : "badge"}>
              <i />
              {start ? "Running" : "Idle"}
            </span>
          </h1>
          {page === 0 ? (
            <>
              <div className="hero">
                <small>
                  <Activity /> {start ? "CHRISTMAS ACTIVE" : "CHRISTMAS"}
                </small>
                <h2 className="farm-title">Farm Gingerbread Chests</h2>
                <p className="session-status" role="status">
                  {session.message ||
                    "Open Roblox chat before starting. Press F8 to stop."}
                </p>
                <div className="row">
                  {control}
                  <button onClick={() => go(4)}>
                    <Snowflake />
                    Christmas
                  </button>
                </div>
              </div>
              <div className="metrics">
                {[Timer, BellRing, MapPin].map((Icon, i) => (
                  <section key={i}>
                    <b>
                      <Icon />
                    </b>
                    <div>
                      {["Session time", "Chest alerts", "Zone clicks"][i]}
                      <h3>
                        {[format(seconds), session.alerts, session.visits][i]}
                      </h3>
                    </div>
                  </section>
                ))}
              </div>
              <div className="panels">
                <section>
                  <header>Teleport route</header>
                  <div className="feature">
                    <MapPin />
                    Shop first
                  </div>
                  <div className="feature">
                    <BellRing />
                    Visible alerts once, then new alerts
                  </div>
                  <div className="feature">
                    <Timer />
                    0.5 second mouse glide
                  </div>
                </section>
                {history(expanded)}
              </div>
            </>
          ) : page < 4 ? (
            <section>
              <header>
                {active.name}
                <button className="link" onClick={() => go(0)}>
                  Dashboard <ChevronRight />
                </button>
              </header>
              {featureControl(page - 1)}
              <p>
                {
                  [
                    "Saved preference only. Start Gingerbread Chests from Christmas.",
                    "This preference is saved. Automatic hatching is unavailable.",
                    "This preference is saved. Automatic claiming is unavailable.",
                  ][page - 1]
                }
              </p>
            </section>
          ) : page === 4 ? (
            <>
              <div className="hero winter">
                <small>
                  <Snowflake /> CHRISTMAS EVENT
                </small>
                <h2>
                  Gingerbread
                  <br />
                  Chests
                </h2>
                <p>{active.name}</p>
              </div>
              <section className="season">
                <header>Event farming</header>
                <div className="feature">
                  <b>
                    <CandyCane />
                  </b>
                  <span>Farm Gingerbread Chests</span>
                  <div className="row farm-action">{control}</div>
                </div>
                <p role="status" className="session-status">
                  {session.message ||
                    "Open Roblox with chat visible. PSXC selects Shop, then visits announced zones."}
                </p>
              </section>
            </>
          ) : (
            <>
              <section>
                <header>Saved profiles</header>
                {prefs.profiles.map((p, i) => (
                  <button
                    key={i}
                    disabled={!!start}
                    className={"profile " + (active === p ? "selected" : "")}
                    onClick={() => {
                      set({ ...prefs, selected: i });
                      tick(0);

                      go(0);
                    }}
                  >
                    <Layers />
                    {p.name}
                    {active === p && <Check />}
                  </button>
                ))}
                <form
                  className="row"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (start || !name.trim()) return;
                    set({
                      ...prefs,
                      selected: prefs.profiles.length,
                      profiles: [
                        ...prefs.profiles,
                        { name: name.trim(), enabled: [true, false, false] },
                      ],
                    });

                    type("");
                    tick(0);
                    go(0);
                  }}
                >
                  <input
                    placeholder="New profile name"
                    maxLength={24}
                    value={name}
                    onChange={(e) => type(e.target.value)}
                  />
                  <button
                    className="primary"
                    disabled={
                      !!start ||
                      !name.trim() ||
                      prefs.profiles.some(
                        (p) =>
                          p.name.toLowerCase() === name.trim().toLowerCase(),
                      )
                    }
                  >
                    <Plus />
                    Create profile
                  </button>
                </form>
              </section>
              <section>
                <header>Preferences</header>
                <div className="feature">
                  Interface animations
                  <button
                    role="switch"
                    aria-label="Interface animations"
                    aria-checked={prefs.motion}
                    onClick={() => set({ ...prefs, motion: !prefs.motion })}
                  />
                </div>
                <p>
                  Profiles and preferences are saved on this PC. Activity clears
                  on exit.
                </p>
              </section>
            </>
          )}
          <p className="hint">
            {!win
              ? "Use the Windows app to start."
              : "F8 stops • Keep Roblox focused and chat visible. Teleport only. Chest breaking is unavailable."}
          </p>
        </article>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
