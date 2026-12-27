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
  Route,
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
import logo from "./logo.svg";
import chest from "./chest.svg";
import sky from "./sky.svg";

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
  const history = (
    <section className="feed">
      <header>
        <Activity /> Activity
        {events.length > 4 && (
          <button className="link" onClick={() => expand(!expanded)}>
            {expanded ? "Show less" : "View all"}
            <ChevronRight />
          </button>
        )}
      </header>
      {events.length ? (
        events.slice(0, expanded ? 60 : 4).map((event, i) => (
          <div className="entry" key={i}>
            <i />
            {event}
          </div>
        ))
      ) : (
        <div className="empty">
          <Radio />
          <h4>No activity yet</h4>
          <p>Chest alerts and zone clicks will appear here.</p>
        </div>
      )}
    </section>
  );
  const stats = (
    <section className="metrics">
      {[Timer, BellRing, MapPin].map((Icon, i) => (
        <div className="metric" key={i}>
          <b>
            <Icon />
          </b>
          <div>
            <span>{["Session time", "Chest alerts", "Zone clicks"][i]}</span>
            <h3>{[format(seconds), session.alerts, session.visits][i]}</h3>
          </div>
        </div>
      ))}
    </section>
  );
  const route = (
    <section className="route">
      <header>
        <Route />
        Teleport route
      </header>
      {[Store, MessagesSquare, MapPin].map((Icon, i) => (
        <div key={i} className="step">
          <b>
            <Icon />
          </b>
          <div>
            <h4>{["Start at Shop", "Read chat", "Visit the zone"][i]}</h4>
            <p>
              {
                [
                  "Scroll to the top of Teleport.",
                  "Check visible alerts once, then watch for new ones.",
                  "Glide to the matching row in 0.5 seconds.",
                ][i]
              }
            </p>
          </div>
        </div>
      ))}
    </section>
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
  const seasonal = page === 4;
  const hero = (
    <div className={"hero" + (seasonal ? " festive" : "")}>
      <img className="art" alt="" src={seasonal ? chest : sky} />
      <div className="copy">
        <small>
          <Snowflake /> {seasonal ? "Event farming" : "Christmas event"}
        </small>
        <h2>Farm Gingerbread Chests</h2>
        <p className="status" role="status">
          {session.message ||
            "Keep Roblox focused with chat open. PSXC handles teleporting only."}
        </p>
        <div className="row">
          {control}
          {!seasonal && (
            <button className="more" onClick={() => go(4)}>
              Event details
              <ArrowUpRight />
            </button>
          )}
          {seasonal && (
            <span className="shortcut">
              <kbd>F8</kbd> Stop session
            </span>
          )}
        </div>
      </div>
    </div>
  );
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
            Pet Simulator X <i /> PSXC 1.1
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
        <article key={page}>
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
              {hero}
              {stats}
              <div className="panels">
                {route}
                {history}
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
              {hero}
              <div className="panels">
                {route}
                <section className="tips">
                  <header>
                    <CandyCane />
                    Before you start
                  </header>
                  {[
                    "Open Roblox Player and unlock the cursor.",
                    "Keep the teleport remote and English chat visible.",
                    "Leave Roblox in focus while PSXC moves the mouse.",
                  ].map((t) => (
                    <div className="tip" key={t}>
                      <CheckCircle2 />
                      {t}
                    </div>
                  ))}
                </section>
              </div>
              {stats}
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
            {!win ? (
              "Use the Windows app to start."
            ) : (
              <>
                <kbd>F8</kbd> Stop session <i /> Switching away from Roblox also
                stops the session.
              </>
            )}
          </p>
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
    [logo, sky, chest].map((src) => {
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
