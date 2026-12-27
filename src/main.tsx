import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { isTauri } from "@tauri-apps/api/core";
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
  Repeat2,
  MousePointerClick,
  ChevronRight,
  Pickaxe,
  Egg,
  Gift,
  Activity,
  CheckCircle2,
  Plus,
  Check,
  FlaskConical,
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
const format = (n: number) =>
  [Math.floor(n / 3600), Math.floor(n / 60) % 60, n % 60]
    .map((i) => String(i).padStart(2, "0"))
    .join(":");
function App() {
  const [prefs, set] = useState<typeof initial>(
    () =>
      JSON.parse(
        localStorage.getItem("psxc-preview") ??
          localStorage.getItem("nexus-preview") ??
          "null",
      ) || initial,
  );
  const [page, go] = useState(0),
    [start, run] = useState(0),
    [seconds, tick] = useState(0),
    [name, type] = useState("");
  const [events, log] = useState<string[]>(["Preview loaded"]);
  const [expanded, expand] = useState(false);
  const active = prefs.profiles[prefs.selected];
  const count = active.enabled.filter(Boolean).length;
  function note(s: string) {
    log((old) => [s, ...old].slice(0, 100));
  }
  function toggle() {
    if (start) {
      run(0);
      note("Stopped at " + format(seconds));
    } else if (count) {
      tick(0);
      run(Date.now());
      note("Started " + active.name);
    }
  }
  useEffect(() => {
    localStorage.setItem("psxc-preview", JSON.stringify(prefs));
  }, [prefs]);
  useEffect(() => {
    if (!start) return;
    const id = setInterval(
      () => tick(Math.floor((Date.now() - start) / 1000)),
      250,
    );
    return () => clearInterval(id);
  }, [start]);
  function change(i: number) {
    const enabled = active.enabled.map((v, j) => (j === i ? !v : v));
    set({
      ...prefs,
      profiles: prefs.profiles.map((p, j) =>
        j === prefs.selected ? { ...p, enabled } : p,
      ),
    });
    note(features[i] + (enabled[i] ? " enabled" : " disabled"));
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
          <FlaskConical /> Preview &nbsp; v0.2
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
              {start ? "Simulating" : "Simulation only"}
            </span>
          </h1>
          {page === 0 ? (
            <>
              <div className="hero">
                <small>
                  <Activity /> {start ? "RUNNING" : "READY TO PREVIEW"}
                </small>
                <h2>Pet Simulator X</h2>
                <p>
                  {active.name} &nbsp; · &nbsp; {count} of 3 enabled
                </p>
                <div className="row">
                  <button
                    disabled={!count}
                    className={start ? "stop" : "primary"}
                    onClick={toggle}
                  >
                    {start ? (
                      <>
                        <Square fill="currentColor" />
                        Stop preview
                      </>
                    ) : (
                      <>
                        <Play fill="currentColor" />
                        Start preview
                      </>
                    )}
                  </button>
                  <button onClick={() => go(4)}>
                    <Snowflake />
                    Christmas
                  </button>
                </div>
              </div>
              <div className="metrics">
                {[Timer, Repeat2, MousePointerClick].map((Icon, i) => (
                  <section key={i}>
                    <b>
                      <Icon />
                    </b>
                    <div>
                      {["Session time", "Loops", "Actions"][i]}
                      <h3>
                        {
                          [
                            format(seconds),
                            Math.floor(seconds / 5),
                            Math.floor(seconds / 5) * count,
                          ][i]
                        }
                      </h3>
                    </div>
                  </section>
                ))}
              </div>
              <div className="panels">
                <section>
                  <header>Quick controls</header>
                  {features.map((_, i) => featureControl(i))}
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
                    "Include farming in this profile’s preview.",
                    "Include egg hatching in this profile’s preview.",
                    "Include reward claims in this profile’s preview.",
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
                  <span className="soon">Coming soon</span>
                  <button
                    disabled
                    role="switch"
                    aria-checked={false}
                    aria-label="Farm Gingerbread Chests"
                  />
                </div>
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
                      note("Selected " + p.name);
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
                    note("Created " + name.trim());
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
            {start
              ? "Stop the preview on the dashboard to edit controls. "
              : ""}
            {page === 4
              ? "This option is unavailable in the current preview."
              : "Simulated counters only. No input is sent to Roblox."}
          </p>
        </article>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
