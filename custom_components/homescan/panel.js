// HomeScan sidebar. This module is public. Drawings come only over the viewer's HA connection.
const css = `
:host {
  display:block; height:100%; overflow:auto; color:var(--primary-text-color);
  background:var(--primary-background-color); font:14px/1.4 var(--ha-font-family-body,Roboto,sans-serif);
  --card:var(--card-background-color,#fff); --edge:var(--divider-color,#ddd);
  --ink:var(--secondary-text-color,#596674); --blue:var(--primary-color,#0288d1);
  --green:#308342; --floor:color-mix(in srgb,var(--primary-text-color) 5%,var(--card));
  --tint:color-mix(in srgb,#729fde 14%,var(--card));
}
* {box-sizing:border-box}
button {background:none;border:none;color:inherit;font:inherit;cursor:pointer;touch-action:manipulation;padding:0}
button:focus-visible {outline:3px solid var(--blue);outline-offset:2px}
button:disabled {cursor:default}
header {position:sticky;top:0;background:var(--card);z-index:3;border-bottom:1px solid var(--edge)}
nav,main {max-width:1040px;margin:auto;padding:0 16px}
nav {display:flex;overflow:auto;align-items:center;gap:4px}
nav button {min-height:52px;padding:0 14px;white-space:nowrap;border-bottom:2px solid transparent}
nav button[aria-current=true] {color:var(--blue);border-color:currentColor}
h2 {display:flex;align-items:center;gap:9px;font-size:17px;font-weight:500;margin:24px 6px 10px;overflow-wrap:anywhere}
ha-icon {--mdc-icon-size:19px;flex:none}
main {padding-bottom:40px}
.grid {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:9px}
.split {grid-template-columns:repeat(2,minmax(0,1fr));margin-top:9px}
article {background:var(--tint);border:1px solid color-mix(in srgb,#729fde 23%,var(--edge));border-radius:14px;
  padding:12px;color:var(--ink);font-size:13px;overflow-wrap:anywhere}
b {display:block;color:var(--primary-text-color);font-size:19px;margin:3px 0}
.house {background:#235991;color:white;font-size:14px;font-weight:500;border:none;border-radius:17px;padding:16px}
.house b {font-size:32px;line-height:1.2;color:white}
.plan {background:var(--card);border:1px solid var(--edge);border-radius:18px;overflow:hidden}
.map {position:relative}
.plan p {overflow-wrap:anywhere}
svg {display:block;width:100%;height:100%}
polygon,line {fill:none;stroke:var(--ink);stroke-width:2;vector-effect:non-scaling-stroke}
.room {fill:var(--floor);stroke:none}
.lit {fill:color-mix(in srgb,#51b64b 28%,var(--floor))}
.furniture {stroke-width:1;opacity:.32}
.gap {stroke:var(--card);stroke-width:4}
.window {stroke:var(--blue);stroke-width:1.4}
.step {stroke-width:1;opacity:.55}
.pin,.label {position:absolute;transform:translate(-50%,-50%);text-align:center}
.pin {display:grid;place-items:center;border-radius:50%;background:var(--card);border:1px solid var(--edge);color:var(--ink)}
.pin.on {color:white;background:var(--green);border-color:transparent}
.pin.offline {opacity:.5;border-style:dashed}
.pin.armed {outline:3px solid #ed9a18}
.pin.pending {outline:2px dotted var(--blue)}
.pin ha-icon {--mdc-icon-size:var(--icon)}
.pin small {position:absolute;right:-3px;bottom:-2px;background:var(--card);color:var(--ink);border-radius:8px;padding:1px;line-height:1}
.pin small ha-icon {--mdc-icon-size:13px}
.stairs {border:none;border-radius:6px;background:transparent;color:var(--primary-text-color)}
.label {white-space:nowrap;line-height:1.25;text-shadow:0 0 3px var(--card);pointer-events:none}
strong {display:block}
p {margin:12px;color:var(--ink)}
[role=status]:not(:empty) {margin:12px 8px;font-weight:500}
@media(max-width:700px) {
  nav,main {padding-left:8px;padding-right:8px}
  .grid {grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
  .house b {font-size:29px}
  article {padding:10px;font-size:12px}
  b {font-size:17px}
}
`;

function add(parent, tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  parent.append(el);
  return el;
}

function icon(parent, name) {
  add(parent, "ha-icon").setAttribute("icon", "mdi:" + name);
}

function heading(parent, name, title) {
  const h = add(parent, "h2");
  icon(h, name);
  h.append(title);
}

function card(parent, title, value, detail, cls) {
  const box = add(parent, "article", cls, title);
  add(box, "b", "", value);
  if (detail) box.append(detail);
}

function watts(state) {
  const value = Number(state?.state);
  const unit = state?.attributes.unit_of_measurement;
  if (!state?.state.trim() || !Number.isFinite(value)) return null;
  return unit === "kW" ? value * 1000 : unit === "W" ? value : null;
}

function power(value) {
  if (value == null) return "Missing";
  return Math.abs(value) >= 1000 ? (value / 1000).toFixed(2) + " kW" : Math.round(value) + " W";
}

function total(values) {
  const known = values.filter(v => v != null);
  return {sum: known.length ? known.reduce((a,b) => a+b, 0) : null, count: known.length};
}

function powerList(parent, title, symbol, groups) {
  if (!groups.size) return;
  heading(parent, symbol, title);
  const grid = add(parent, "div", "grid");
  for (const [name, values] of groups) {
    const {sum,count} = total(values);
    const note = count && count < values.length ? (values.length-count) + " of " + values.length + " missing" : "";
    card(grid, name.name ?? name, power(sum), note);
  }
}

function device(mark, states) {
  const state = states[mark.entity];
  const domain = mark.entity?.split(".")[0];
  const kind = state?.attributes.device_class;
  const motion = domain === "binary_sensor" && ["motion", "occupancy", "presence"].includes(kind);
  const offline = !state || ["unknown","unavailable"].includes(state.state);
  const names = {light:"lightbulb", fan:"fan", switch:"power-socket-au", media_player:"television",
    lock:"lock", cover:"garage", sensor:"gauge", vent:"air-filter", climate:"thermometer"};
  const symbol = motion ? "motion-sensor" : names[domain] || names[mark.kind] || "tag-outline";
  const active = domain === "media_player" ? state?.state === "playing" : state?.state === "on";
  const lit = !mark.always_on && active && ["light","fan","switch","media_player"].includes(domain);
  let service = null;
  if (!offline && mark.control !== "show" && !["garage","gate","lock","door"].includes(kind)) {
    if (["light","fan","switch"].includes(domain) && ["on","off"].includes(state.state))
      service = active ? "turn_off" : "turn_on";
    if (domain === "media_player" && ["playing","paused","idle"].includes(state.state))
      service = active ? "media_pause" : "media_play";
  }
  return {domain, state, symbol, active, offline, lit, motion: motion && active, service,
    confirm: service && domain === "switch" && mark.control !== "single"};
}

function bounds(points) {
  const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
  return [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
}

function inside([x,y], poly) {
  let yes = false;
  for (let i=0, j=poly.length-1; i<poly.length; j=i++) {
    const [a,b] = poly[i], [c,d] = poly[j];
    if ((b>y) !== (d>y) && x < (c-a)*(y-b)/(d-b)+a) yes = !yes;
  }
  return yes;
}

// Use the measured text box, including the motion line. Keep an awkward label
// below the plan when there is no safe spot inside the room.
function labelPosition(label, polygons, occupied) {
  const w = label.offsetWidth/2 + 4, h = label.offsetHeight/2 + 3;
  for (const poly of polygons) {
    const [l,t,r,b] = bounds(poly);
    if (r-l < 2*w || b-t < 2*h) continue;
    const cx = (l+r)/2, cy = (t+b)/2;
    let best = Infinity, position;
    for (let y=t+h; y<=b-h; y+=5) {
      for (let x=l+w; x<=r-w; x+=5) {
        const cost = (x-cx)**2 + (y-cy)**2;
        if (cost >= best || occupied.some(([a,b,c,d]) => x+w>a && x-w<c && y+h>b && y-h<d)) continue;
        if (![[x-w,y-h],[x+w,y-h],[x+w,y+h],[x-w,y+h],[x,y]].every(p => inside(p,poly))) continue;
        best = cost;
        position = [x,y];
      }
    }
    if (position) {
      const [x,y] = position;
      occupied.push([x-w,y-h,x+w,y+h]);
      return position;
    }
  }
}

function draw(parent, floor, states, panel) {
  const card = add(parent,"div","plan");
  const rooms = floor.rooms.filter(r => r.layout);
  const points = rooms.flatMap(({layout:s}) => [
    ...s.floors.flat(), ...s.walls.flat(), ...s.stairs.flatMap(t => t.outline), ...s.marks.map(m => m.at)
  ]);
  if (!points.length) {
    add(card,"p","","Send the drawing from Files in HomeScan on your iPhone.");
    return;
  }
  const map = add(card,"div","map");
  const width = map.clientWidth;
  if (!width) return;
  const size = width < 540 ? 31 : 44;
  const pad = size/2 + 5;
  const [l,t,r,b] = bounds(points);
  const scale = Math.min((width-2*pad)/Math.max(.1,r-l), (width*1.55-2*pad)/Math.max(.1,b-t));
  const height = Math.max(150, (b-t)*scale+2*pad);
  map.style.height = height + "px";
  const project = ([x,y]) => [width/2+(x-(l+r)/2)*scale, height/2+(y-(t+b)/2)*scale];
  const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
  map.append(svg);
  function shape(cls, points) {
    const polygon = points.length > 2;
    const node = document.createElementNS(svg.namespaceURI,polygon ? "polygon":"line");
    node.setAttribute("class",cls);
    if (polygon) node.setAttribute("points",points.join(" "));
    else ["x1","y1","x2","y2"].forEach((attr,i) => node.setAttribute(attr,points[i>>1][i%2]));
    svg.append(node);
  }
  const occupied = [];
  // A rotated wall's bounding box can span most of its room.
  function avoidLine([a,b]) {
    const span = Math.min(Math.abs(a[0]-b[0]),Math.abs(a[1]-b[1]));
    const pieces = Math.min(128, Math.ceil(span/6) || 1);
    let start = a;
    for (let i=1; i<=pieces; i++) {
      const end = a.map((v,k) => v+(b[k]-v)*i/pieces);
      occupied.push(bounds([start,end]));
      start = end;
    }
  }
  function place(node,[x,y]) {
    node.style.left = x+"px";
    node.style.top = y+"px";
  }
  function pin(pos, symbol, title, cls, action) {
    const [x,y] = pos;
    occupied.push([x-size/2,y-size/2,x+size/2,y+size/2]);
    const el = add(map,"button","pin "+cls);
    el.title = title;
    el.setAttribute("aria-label",title);
    el.style.width = el.style.height = size+"px";
    el.style.setProperty("--icon",Math.round(size*.59)+"px");
    place(el,pos);
    icon(el,symbol);
    el.disabled = !action;
    el.onclick = action;
    return el;
  }
  const drawings = rooms.map(room => {
    const s = room.layout;
    const devices = s.marks.map(mark => device(mark,states));
    const polygons = s.floors.map(poly => poly.map(project));
    for (const poly of polygons) shape(devices.some(d => d.lit) ? "room lit" : "room",poly);
    return {room,s,devices,polygons};
  });
  for (const {s} of drawings) {
    for (const poly of s.furniture) shape("furniture",poly.map(project));
    for (const wall of s.walls) {
      const ends = wall.map(project);
      shape("wall",ends);
      avoidLine(ends);
    }
    for (const stair of s.stairs) {
      const [a,b,c,d] = stair.outline.map(project);
      shape("step",[a,b,c,d]);
      const between = (a,b,f) => a.map((v,i) => v+(b[i]-v)*f);
      for (let i=1; i<10; ++i) shape("step",[between(a,d,i/10),between(b,c,i/10)]);
      occupied.push(bounds([a,b,c,d]));
      const dest = panel.plan.storeys.find(f => f.id === stair.destination);
      if (dest) pin(between(a,c,.5),"stairs","Go to "+dest.name,"stairs",() => panel.go(dest.id));
    }
  }
  for (const {s} of drawings) {
    for (const gap of [...s.doors,...s.openings,...s.windows]) {
      const ends = gap.map(project);
      shape("gap",ends);
      if (s.windows.includes(gap)) shape("window",ends);
      avoidLine(ends);
    }
  }
  for (const {s,devices} of drawings) {
    s.marks.forEach((m,i) => {
      const d = devices[i], id = m.entity;
      const pending = panel.pending.has(id);
      const armed = d.confirm && panel.armed?.id === id && panel.armed.state === d.state.state;
      const title = (d.state?.attributes.friendly_name || id || m.kind) + ", " +
        (armed ? "tap again" : d.state?.state || "unavailable");
      const cls = (d.offline ? "offline" : d.lit ? "on" : "") + (armed ? " armed":"") + (pending ? " pending":"");
      const el = pin(project(m.at),d.symbol,title,cls,d.service && !pending ? () => panel.control(m) : null);
      if (d.confirm) icon(add(el,"small"),armed ? "lock-open-outline":"lock-outline");
    });
  }
  map.style.fontSize = (width < 540 ? 11 : 14) + "px";
  for (const {room,devices,polygons} of drawings) {
    const label = add(map,"div","label",room.name);
    if (devices.some(d => d.motion)) add(label,"strong","","Motion now");
    const pos = labelPosition(label,polygons,occupied);
    if (pos) place(label,pos);
    else {
      label.className = "";
      add(card,"p").append(label);
    }
  }
}

class HomeScanPanel extends HTMLElement {
  constructor() {
    super();
    this.root = this.attachShadow({mode:"open"});
    add(this.root,"style","",css);
    this.header = add(this.root,"header");
    this.main = add(this.root,"main");
    this.pending = new Map();
    this.watched = new Set();
    this.sequence = 0;
    this.resize = new ResizeObserver(() => {
      if (this.width !== this.main.clientWidth) {
        this.width = this.main.clientWidth;
        this.render();
      }
    });
  }

  connectedCallback() {
    this.resize.observe(this.main);
    this.connect();
  }

  disconnectedCallback() {
    this.resize.disconnect();
    this.disconnect();
  }

  set hass(value) {
    const old = this.ha;
    this.ha = value;
    if (!this.isConnected) return;
    if (value.connection !== this.connection) {
      this.disconnect();
      this.connect();
      return;
    }
    if (old?.themes !== value.themes || Array.from(this.watched).some(id => old?.states[id] !== value.states[id])) {
      for (const [id,task] of this.pending) {
        if (value.states[id]?.state !== task.before) {
          clearTimeout(task.timer);
          this.pending.delete(id);
        }
      }
      this.render();
    }
  }

  connect() {
    if (!this.ha || this.connection) return;
    const conn = this.connection = this.ha.connection;
    this.ready = () => this.load();
    this.lost = () => {
      this.sequence++;
      this.offline = true;
      this.clearActions();
      this.render();
    };
    conn.addEventListener("ready",this.ready);
    conn.addEventListener("disconnected",this.lost);
    this.subscriptions = ["homescan_plan_updated","entity_registry_updated"].map(event =>
      conn.subscribeEvents(() => {
        clearTimeout(this.reload);
        this.reload = setTimeout(() => this.load(),200);
      },event).catch(() => null)
    );
    this.load();
  }

  clearActions() {
    this.armed = null;
    clearTimeout(this.expiry);
    for (const task of this.pending.values()) clearTimeout(task.timer);
    this.pending.clear();
    this.notice = "";
  }

  disconnect() {
    this.sequence++;
    clearTimeout(this.reload);
    this.clearActions();
    if (!this.connection) return;
    this.connection.removeEventListener("ready",this.ready);
    this.connection.removeEventListener("disconnected",this.lost);
    for (const sub of this.subscriptions) sub.then(stop => stop?.());
    this.connection = null;
    this.plan = null;
  }

  async load() {
    if (!this.connection) return;
    const seq = ++this.sequence;
    try {
      const plan = await this.ha.callWS({type:"homescan/plan/get"});
      if (seq !== this.sequence) return;
      this.offline = false;
      if (this.plan?.id !== plan?.id) {
        this.floor = null;
        this.clearActions();
      }
      this.plan = plan;
      this.watched.clear();
      if (plan) {
        if (plan.house) this.watched.add(plan.house);
        for (const floor of plan.storeys) for (const room of floor.rooms) {
          for (const m of room.layout?.marks || []) {
            if (m.entity) this.watched.add(m.entity);
            if (m.meter) this.watched.add(m.meter);
          }
        }
      }
    } catch {
      if (seq !== this.sequence) return;
      this.offline = true;
    }
    this.render();
  }

  go(id) {
    this.floor = id;
    clearTimeout(this.expiry);
    this.armed = null;
    this.notice = "";
    this.render();
  }

  async control(mark) {
    const id = mark.entity;
    if (this.offline || this.pending.has(id)) return;
    const d = device(mark,this.ha.states);
    if (!d.service) return;
    const armed = this.armed;
    this.armed = null;
    clearTimeout(this.expiry);
    if (d.confirm && (armed?.id !== id || armed.state !== d.state.state || performance.now() > armed.until)) {
      this.armed = {id,state:d.state.state,until:performance.now()+4000};
      this.notice = "Tap again to switch " + (d.active ? "off" : "on") + ".";
      this.expiry = setTimeout(() => { this.armed = null; this.notice = ""; this.render(); },4000);
      this.render();
      return;
    }
    this.notice = "";
    const task = {before:d.state.state};
    const fail = message => {
      if (this.pending.get(id) !== task) return;
      clearTimeout(task.timer);
      this.pending.delete(id);
      this.notice = (d.state.attributes.friendly_name || id) + " · " + message;
      this.render();
    };
    task.timer = setTimeout(() => fail("No response"),5000);
    this.pending.set(id,task);
    this.render();
    try {
      await this.ha.callService(d.domain,d.service,{entity_id:id});
    } catch {
      fail("Home Assistant refused the command");
    }
  }

  render() {
    const {main,plan} = this;
    this.header.replaceChildren();
    main.replaceChildren();
    if (!this.ha) return;
    const nav = add(this.header,"nav");
    const menu = add(nav,"ha-menu-button");
    menu.hass = this.ha;
    menu.narrow = this.narrow;
    if (this.offline) {
      add(main,"p","","Home Assistant is offline. Live readings and controls are unavailable.");
      add(main,"button","","Try again").onclick = () => this.load();
      return;
    }
    const floor = plan?.storeys.find(f => f.id === this.floor) || plan?.storeys[0];
    if (!floor) {
      heading(main,"floor-plan","HomeScan");
      add(main,"p","","Open your plan on iPhone and choose Files → Send plan.");
      return;
    }
    for (const f of plan.storeys) {
      const tab = add(nav,"button","",f.name);
      tab.setAttribute("aria-current",String(f === floor));
      tab.onclick = () => this.go(f.id);
    }
    const states = this.ha.states;
    const plugs = [], rooms = new Map(), sets = new Map();
    for (const f of plan.storeys) for (const room of f.rooms) {
      const values = [];
      for (const mark of room.layout?.marks || []) {
        if (!("meter" in mark)) continue;
        const reading = watts(states[mark.meter]);
        plugs.push(reading);
        values.push(reading);
        if (mark.group) {
          if (!sets.has(mark.group)) sets.set(mark.group,[]);
          sets.get(mark.group).push(reading);
        }
      }
      if (values.length && floor === f) rooms.set(room,values);
    }
    if ("house" in plan || plugs.length) {
      heading(main,"flash","Power now");
      const house = watts(states[plan.house]);
      const {sum,count} = total(plugs);
      card(main,"House","house" in plan ? power(house) : "Not set",null,"house");
      if (plugs.length) {
        const grid = add(main,"div","grid split");
        card(grid,"On plugs",power(sum),count+" of "+plugs.length+" plugs");
        const rest = house != null && sum != null && house >= sum ? house-sum : null;
        card(grid,"Car charger, aircon and the rest",power(rest),count < plugs.length ? "Includes unreported plugs" : "");
      }
    }
    heading(main,"floor-plan",floor.name);
    draw(main,floor,states,this);
    add(main,"div","",this.notice || "").setAttribute("role","status");
    powerList(main,"Power by room","door",rooms);
    powerList(main,"Power by set","power-socket-au",sets);
  }
}
if (!customElements.get("homescan-panel")) customElements.define("homescan-panel",HomeScanPanel);
