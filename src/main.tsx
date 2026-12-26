import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { isTauri } from "@tauri-apps/api/core";
import {
  LayoutGrid,
  Layers,
  Settings2,
  ScrollText,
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
  SlidersHorizontal,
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
const nav = [LayoutGrid, Layers, ScrollText, Settings2];
const pages = ["Dashboard", "Profiles", "Activity log", "Settings"];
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
      JSON.parse(localStorage.getItem("nexus-preview") || "null") || initial,
  );
  const [page, go] = useState(0),
    [start, run] = useState(0),
    [seconds, tick] = useState(0),
    [name, type] = useState("");
  const [events, log] = useState<string[]>(["Preview loaded"]);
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
    localStorage.setItem("nexus-preview", JSON.stringify(prefs));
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
  const history = (all: boolean) => (
    <section>
      <header>
        Activity{" "}
        {all ? (
          "log"
        ) : (
          <button className="link" onClick={() => go(2)}>
            View all <ChevronRight />
          </button>
        )}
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
          <img src={logo} />
          Nexus
        </strong>
        <small>WORKSPACE</small>
        {pages.map((s, i) => {
          const Icon = nav[i];
          return (
            <button
              key={s}
              className={page === i ? "selected" : ""}
              onClick={() => go(i)}
            >
              <Icon />
              {s}
            </button>
          );
        })}
        <footer>
          <FlaskConical /> Preview &nbsp; v0.1
        </footer>
      </aside>
      <main>
        <div className="title" data-tauri-drag-region="">
          <span data-tauri-drag-region="">
            Nexus &nbsp; / &nbsp; Pet Simulator X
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
        <article>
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
                  <button onClick={() => go(1)}>
                    <SlidersHorizontal />
                    Profiles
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
                  {features.map((f, i) => {
                    const Icon = icons[i];
                    return (
                      <div key={f} className="feature">
                        <Icon />
                        {f}
                        <button
                          disabled={!!start}
                          aria-label={f}
                          role="switch"
                          aria-checked={active.enabled[i]}
                          onClick={() => change(i)}
                        />
                      </div>
                    );
                  })}
                </section>
                {history(false)}
              </div>
            </>
          ) : page === 1 ? (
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
                      (p) => p.name.toLowerCase() === name.trim().toLowerCase(),
                    )
                  }
                >
                  <Plus />
                  Create profile
                </button>
              </form>
            </section>
          ) : page === 2 ? (
            history(true)
          ) : (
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
          )}
          <p className="hint">
            {start
              ? "Stop the preview on the dashboard to edit controls. "
              : ""}
            Simulated counters only. No input is sent to Roblox.
          </p>
        </article>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
