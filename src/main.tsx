import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { invoke, isTauri } from "@tauri-apps/api/core";
import {
  Snowflake,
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
  Plus,
  Check,
  ArrowUpRight,
  Radio,
  CircleAlert,
  Store,
  MessagesSquare,
  ChevronsUpDown,
} from "lucide-react";
import "@fontsource/inter/latin-500.css";
import "@fontsource/inter/latin-600.css";
import "@fontsource/sora/latin-700.css";
import "./style.css";
import aurora from "./aurora.svg";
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
type Point = { x: number; y: number; w: number; h: number };
const initial = {
  delay: 335,
  backend: "auto",
  remote: null as Point | null,
  shop: null as Point | null,
  selected: 0,
  profiles: [
    { name: "Main profile", enabled: [true, false, true] },
    { name: "Hatch session", enabled: [false, true, false] },
  ],
  motion: true,
  glide: 500,
  hold: 100,
  history: true,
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
type Preferences = typeof initial;
function restore(): Preferences {
  const raw =
    localStorage.getItem("psxc") ??
    localStorage.getItem("psxc-preview") ??
    localStorage.getItem("nexus-preview");
  if (!raw) return initial;
  const data = JSON.parse(raw);
  if (
    !data ||
    !Array.isArray(data.profiles) ||
    !data.profiles.length ||
    !data.profiles.every(
      (item: Preferences["profiles"][number]) =>
        item && typeof item.name === "string" && Array.isArray(item.enabled),
    )
  )
    throw new Error("Invalid profile");
  return {
    ...initial,
    ...data,
    selected:
      Number.isInteger(data.selected) && data.profiles[data.selected]
        ? data.selected
        : 0,
    motion: data.motion !== false,
  };
}
type Boot = {
  prefs: Preferences;
  session: Session;
  warning: string;
  writable: boolean;
};
function App({ boot }: { boot: Boot }) {
  const [prefs, set] = useState(boot.prefs);
  const [warning, warn] = useState(boot.warning);
  useEffect(() => {
    const node = document.getElementById("boot");
    if (!node) return;
    const root = document.getElementById("root")!;
    const done = () => {
      node.remove();
      root.inert = false;
    };
    if (
      !prefs.motion ||
      matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      done();
      return;
    }
    node.classList.add("done");
    setTimeout(done, 330);
  }, []);
  const [page, go] = useState(0),
    [start, run] = useState(boot.session.running ? Date.now() : 0),
    [seconds, tick] = useState(0),
    [name, type] = useState("");
  const [session, status] = useState<Session>(boot.session);
  const [busy, setBusy] = useState(false);
  const [expanded, expand] = useState(false);
  const [available, availability] = useState(false);
  useEffect(() => {
    if (win)
      invoke<boolean>("has_autoit")
        .then(availability)
        .catch(() => availability(false));
  }, []);
  async function pick(key: "shop" | "remote") {
    if (!win || start || busy) return;
    setBusy(true);
    try {
      if (boot.writable) warn("");
      const point = await invoke<Point>("pick_point");
      set((prev) => ({ ...prev, [key]: point }));
    } catch (e) {
      warn(String(e));
    } finally {
      setBusy(false);
    }
  }
  const active = prefs.profiles[prefs.selected];
  const events = session.events;
  async function toggle() {
    if (!win || busy) return;
    setBusy(true);
    try {
      if (start) {
        await invoke("stop_farm");
      } else {
        if (boot.writable) warn("");
        await invoke("start_farm", {
          glide: prefs.glide,
          delay: prefs.delay,
          backend: prefs.backend,
          remote: prefs.remote,
          shop: prefs.shop,
          hold: prefs.hold,
          history: prefs.history,
        });
        tick(0);
        status({
          ...idle,
          running: true,
          message: "Focusing Roblox Player",
        });
        run(Date.now());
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
    if (!boot.writable) return;
    try {
      localStorage.setItem("psxc", JSON.stringify(prefs));
    } catch {
      warn("Profile changes could not be saved on this PC.");
    }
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
  const Feature = icons[page - 1] ?? Pickaxe;
  const history = (
    <section className="journal">
      <header>
        <Activity /> Session activity{" "}
        {events.length > 5 && (
          <button className="link" onClick={() => expand(!expanded)}>
            {expanded ? "Collapse" : "All events"}
            <ChevronRight />
          </button>
        )}
      </header>
      {events.length ? (
        <ol>
          {events.slice(0, expanded ? 60 : 5).map((event, i) => (
            <li key={i}>{event}</li>
          ))}
        </ol>
      ) : (
        <div className="quiet">
          <Radio />
          <div>
            <h4>Waiting for a session</h4>
            <p>Teleport attempts and alerts will appear here.</p>
          </div>
        </div>
      )}
    </section>
  );
  const stats = (
    <div className="summary">
      {[Timer, BellRing, MapPin].map((Icon, i) => (
        <div key={i}>
          <span>
            <Icon />
            {["Session time", "Chest alerts", "Zone clicks"][i]}
          </span>
          <h3>{[format(seconds), session.alerts, session.visits][i]}</h3>
        </div>
      ))}
    </div>
  );
  function slider(
    k: "glide" | "hold" | "delay",
    label: string,
    min: number,
    max: number,
    step: number,
  ) {
    return (
      <label className="tuning">
        <span>
          {label}
          <output>{prefs[k]} ms</output>
        </span>
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={prefs[k]}
          disabled={!!start}
          style={{
            background:
              "linear-gradient(to right,var(--accent) " +
              ((prefs[k] - min) * 100) / (max - min) +
              "%, #323943 0)",
          }}
          onChange={(e) => set({ ...prefs, [k]: +e.target.value })}
        />
      </label>
    );
  }
  const task = (
    <div className="task">
      <img alt="" className="scene" src={aurora} />
      <div className="flakes" aria-hidden="true" />
      <div className="taskContent">
        <small>
          <Snowflake />
          Christmas event
        </small>
        <h2>Farm Gingerbread Chests</h2>
        <div className="actions">
          {control}
          {page === 0 ? (
            <button onClick={() => go(4)}>
              Customize
              <Settings2 />
            </button>
          ) : (
            <span>
              <kbd>F8</kbd> Stop
            </span>
          )}
        </div>
      </div>
    </div>
  );
  const plan = (
    <section className="plan">
      <div className="map" aria-hidden="true">
        <svg viewBox="0 0 320 126" fill="none">
          {Array.from({ length: 14 }, (_, i) => (
            <path
              key={i}
              transform={"translate(" + i * 4 + " " + i * 7 + ")"}
              d="M-80 54Q16 -41 98 2T215 5T359 -33"
              stroke="currentColor"
              strokeOpacity=".18"
            />
          ))}
          <path
            d="M42 88C95 91 70 28 143 55S213 103 264 34"
            stroke="#d1c6ff"
            strokeDasharray="4 5"
            strokeWidth="2.4"
          />
          {[
            [42, 88],
            [143, 55],
            [264, 34],
          ].map(([x, y], i) => (
            <g key={i}>
              <circle cx={x} cy={y} r="17" fill="#8bddff" opacity=".13" />
              <circle
                cx={x}
                cy={y}
                r="9"
                fill="#4d37b2"
                stroke="#94f1ff"
                strokeWidth="2"
              />
              <circle cx={x} cy={y} r="3.2" fill="#94f1ff" />
            </g>
          ))}
        </svg>
      </div>
      <header>Teleport route</header>
      <div className="line">
        <Store />
        Click Roblox, then visit Shop
      </div>
      <div className="line">
        <MessagesSquare />
        {prefs.history ? "Visible and new alerts" : "New alerts only"}
      </div>
      <div className="line">
        <MapPin />
        Announced zone
      </div>
    </section>
  );
  const result = session.message && (
    <div className="result" role="status">
      <Activity />
      {session.message}
    </div>
  );
  const tab = (i: number) => {
    const Icon = nav[i];
    return (
      <button
        key={i}
        className={
          "tab " + (i === 4 ? "seasonal " : "") + (page === i ? "selected" : "")
        }
        aria-current={page === i ? "page" : undefined}
        onClick={() => go(i)}
      >
        <Icon />
        {pages[i]}
        {i === 4 && <span aria-hidden="true">Event</span>}
      </button>
    );
  };
  return (
    <div className={prefs.motion ? "app" : "app still"}>
      <aside>
        <strong data-tauri-drag-region="">
          <img src={logo} alt="" />
          PSXC
        </strong>
        <nav aria-label="Navigation">
          {tab(4)}
          <small>Workspace</small>
          {[0, 1, 2, 3].map(tab)}
        </nav>
        <div className="lower">
          {tab(5)}
          <button
            className="account"
            onClick={() => go(5)}
            title="Manage profiles"
          >
            <b>
              <Layers />
            </b>
            <div>
              <span>Active profile</span>
              <h4>{active.name}</h4>
            </div>
            <ChevronsUpDown />
          </button>
        </div>
      </aside>
      <main>
        <div className="title" data-tauri-drag-region="">
          <span data-tauri-drag-region="">
            Pet Simulator X <i /> PSXC 1.4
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
        <article key={page} data-page={page}>
          <div className="heading">
            <h1>{pages[page]}</h1>
            <span className={"badge" + (start ? " on" : "")}>
              <i />
              {start ? "Running" : "Idle"}
            </span>
          </div>
          {warning && (
            <div className="notice" role="alert">
              <CircleAlert />
              {warning}
            </div>
          )}
          {page === 0 ? (
            <>
              {task}
              {result}
              {stats}
              <div className="split">
                {history}
                <section className="compact">
                  <header>
                    <Settings2 />
                    Session settings
                  </header>
                  <dl>
                    <dt>Mouse glide</dt>
                    <dd>{prefs.glide} ms</dd>
                    <dt>Before click</dt>
                    <dd>{prefs.delay} ms</dd>
                    <dt>Click hold</dt>
                    <dd>{prefs.hold} ms</dd>
                    <dt>Existing alerts</dt>
                    <dd>{prefs.history ? "Visit once" : "Ignore"}</dd>
                  </dl>
                  <button className="detail" onClick={() => go(4)}>
                    Configure Christmas
                    <ArrowUpRight />
                  </button>
                </section>
              </div>
            </>
          ) : page === 4 ? (
            <>
              {task}
              {result}
              <div className="split">
                <section className="tuner">
                  <header>
                    <Settings2 />
                    Movement{" "}
                    <button
                      className="link"
                      disabled={!!start}
                      onClick={() =>
                        set({ ...prefs, glide: 500, hold: 100, delay: 335 })
                      }
                    >
                      Reset timing
                    </button>
                  </header>
                  <div
                    className="engines"
                    role="group"
                    aria-label="Click method"
                  >
                    {["auto", "native", "autoit"].map((id, i) => (
                      <button
                        key={id}
                        disabled={
                          !!start || busy || (id === "autoit" && !available)
                        }
                        aria-pressed={prefs.backend === id}
                        onClick={() => set({ ...prefs, backend: id })}
                      >
                        {["Auto", "Windows", "AutoItX"][i]}
                      </button>
                    ))}
                  </div>
                  <p className="method">
                    {available
                      ? prefs.backend === "native"
                        ? "Windows SendInput selected."
                        : "AutoItX available for button presses."
                      : "AutoItX unavailable. Select Auto or Windows."}
                  </p>
                  {slider("glide", "Mouse glide", 200, 900, 25)}
                  {slider("delay", "Pause before click", 0, 1000, 5)}
                  {slider("hold", "Click hold", 60, 200, 10)}
                  <div className="feature">
                    <div>
                      <h4>Visit past alerts once</h4>
                      <p>Include zones already visible in chat.</p>
                    </div>
                    <button
                      aria-label="Visit past alerts once"
                      role="switch"
                      aria-checked={prefs.history}
                      disabled={!!start}
                      onClick={() => set({ ...prefs, history: !prefs.history })}
                    />
                  </div>
                </section>
                <div className="routeStack">
                  {plan}
                  <section className="calibrate">
                    <header>
                      <Settings2 />
                      Calibration
                    </header>
                    <p>
                      Choose Set, hover the button in Roblox and press <b>F7</b>{" "}
                      within 30 seconds. <b>F8</b> cancels. For Shop, open
                      Teleport and scroll to the top first.
                    </p>
                    {(["remote", "shop"] as const).map((k) => {
                      const point = prefs[k];
                      return (
                        <div className="marker" key={k}>
                          <div>
                            <h4>
                              {k === "remote" ? "Teleport remote" : "Shop"}
                            </h4>
                            <small>
                              {point ? point.x + ", " + point.y : "Automatic"}
                            </small>
                          </div>
                          {point && (
                            <button
                              className="link"
                              disabled={busy || !!start}
                              onClick={() => set({ ...prefs, [k]: null })}
                            >
                              Clear
                            </button>
                          )}
                          <button
                            disabled={!win || busy || !!start}
                            onClick={() => pick(k)}
                          >
                            {point ? "Reset point" : "Set"}
                          </button>
                        </div>
                      );
                    })}
                  </section>
                </div>
              </div>
            </>
          ) : page < 4 ? (
            <>
              <section className="module">
                <div className="module-title">
                  <b>
                    <Feature />
                  </b>
                  <div>
                    <small>Profile preference</small>
                    <h2>{features[page - 1]}</h2>
                  </div>
                </div>
                <div className="feature">
                  <div>
                    <h4>Enable for {active.name}</h4>
                    <p>
                      This switch saves your preference.{" "}
                      {
                        [
                          "General farming",
                          "Automatic hatching",
                          "Automatic claiming",
                        ][page - 1]
                      }{" "}
                      is unavailable.
                    </p>
                  </div>
                  <button
                    role="switch"
                    aria-label={features[page - 1]}
                    aria-checked={active.enabled[page - 1]}
                    disabled={!!start}
                    onClick={() => change(page - 1)}
                  />
                </div>
              </section>
              <section className="library">
                <header>Profiles</header>
                {prefs.profiles.map((pr, i) => (
                  <button
                    className="prefrow"
                    key={i}
                    disabled={!!start}
                    onClick={() => set({ ...prefs, selected: i })}
                  >
                    <Layers />
                    {pr.name}
                    {prefs.selected === i && <Check />}
                    <span>{pr.enabled[page - 1] ? "Enabled" : "Off"}</span>
                  </button>
                ))}
                <button className="link" onClick={() => go(5)}>
                  Manage profiles <ArrowUpRight />
                </button>
              </section>
            </>
          ) : (
            <div className="split settings">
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
                <header>Appearance</header>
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
            </div>
          )}
          {(page === 0 || page === 4) && (
            <p className="hint">
              {!win ? (
                "Use the Windows app to start."
              ) : (
                <>
                  <kbd>F8</kbd> Stop session <i /> Start clicks inside Roblox to
                  focus it. Keep chat visible and the cursor unlocked.
                </>
              )}
            </p>
          )}
        </article>
      </main>
    </div>
  );
}

function progress(label: string, n: number) {
  document.getElementById("loading")!.textContent = label;
  document.getElementById("progress")!.style.width = n + "%";
}
async function initialize() {
  const began = performance.now();
  const warnings: string[] = [];
  let prefs = initial,
    writable = true,
    session = idle;
  progress("Restoring profiles…", 22);
  try {
    prefs = restore();
  } catch {
    writable = false;
    warnings.push(
      "Saved profiles could not be read. Existing data was left untouched.",
    );
  }
  const animate =
    prefs.motion && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!animate)
    document
      .querySelectorAll<HTMLElement>(".orbit")
      .forEach((el) => el.classList.add("still"));
  const delay = (ms: number) =>
    new Promise<void>((resolve) => setTimeout(resolve, ms));
  const art = Promise.allSettled(
    [logo, aurora].map((src) => {
      const image = new Image();
      image.src = src;
      return image.decode();
    }),
  );
  const fonts = Promise.allSettled([
    document.fonts.load("500 14px Inter"),
    document.fonts.load("600 14px Inter"),
    document.fonts.load("700 28px Sora"),
  ]);
  if (animate) await delay(130);
  progress("Loading interface…", 48);
  await Promise.race([Promise.all([art, fonts]), delay(3500)]);
  progress("Preparing chat reader…", 75);
  if (win) {
    const timeout = delay(6500).then(() => {
      throw new Error(
        "Startup check timed out. Start will retry the chat reader.",
      );
    });
    try {
      session = await Promise.race([invoke<Session>("farm_status"), timeout]);
      await Promise.race([invoke("prepare_reader"), timeout]);
    } catch (e) {
      warnings.push(String(e));
    }
  }
  if (animate) await delay(Math.max(0, 640 - (performance.now() - began)));
  progress("Opening dashboard…", 100);
  if (animate) await delay(230);
  createRoot(document.getElementById("root")!).render(
    <App boot={{ prefs, session, writable, warning: warnings.join(" ") }} />,
  );
}
initialize().catch(() => {
  progress("Could not finish startup.", 100);
  document.getElementById("retry")!.hidden = false;
});
