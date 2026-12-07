// Browser voice client: microphone -> gateway -> speaker.
// Uses the browser's built-in echo cancellation, so external speakers work in most cases.

const $ = (id) => document.getElementById(id);
const orb = $("orb");
const orbLabel = $("orb-label");
const stateEl = $("state");
const logEl = $("log");
const halfDuplex = $("half-duplex");

const STATE_TEXT = {
  listening: "我在听…",
  user_speaking: "正在听你说…",
  thinking: "思考中…",
  reconnecting: "网络重连中…",
  stopped: "对话已结束，点击重新开始",
};

let ws = null;
let ctx = null;
let stream = null;
let recNode = null;
let playerNode = null;
let active = false;

function addMsg(kind, text) {
  const el = document.createElement("div");
  el.className = `msg ${kind}`;
  el.textContent = text;
  logEl.appendChild(el);
  el.scrollIntoView({ block: "end", behavior: "smooth" });
}

function setState(text) {
  stateEl.textContent = text;
}

function send(obj) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

function setSpeaking(on) {
  orb.classList.toggle("speaking", on);
  if (recNode) recNode.port.postMessage({ type: "mute", value: on && halfDuplex.checked });
}

function handleEvent(ev) {
  switch (ev.type) {
    case "status":
      orb.classList.toggle("listening-user", ev.state === "user_speaking");
      if (STATE_TEXT[ev.state]) setState(STATE_TEXT[ev.state]);
      break;
    case "transcript":
      addMsg(ev.role, ev.text);
      break;
    case "tool":
      addMsg("tool", `⚙ ${ev.name} ${ev.arguments}`);
      break;
    case "tool_result": {
      const r = ev.result || {};
      const tag = r.ok ? "✓" : r.need_confirmation ? "？需确认" : "✗";
      addMsg("tool", `${tag} ${ev.name}${r.reason ? "：" + r.reason : r.error ? "：" + r.error : ""}`);
      break;
    }
    case "audio_start":
      playerNode && playerNode.port.postMessage({ type: "start", itemId: ev.item_id });
      break;
    case "interrupt":
      playerNode && playerNode.port.postMessage({ type: "clear" });
      break;
    case "idle":
      setState("一段时间没说话，已休眠。点击唤醒");
      break;
    case "error":
      addMsg("error", ev.message);
      break;
  }
}

async function start() {
  ctx = new AudioContext({ sampleRate: 24000 });
  await ctx.audioWorklet.addModule("/static/worklets.js");
  stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });

  const src = ctx.createMediaStreamSource(stream);
  recNode = new AudioWorkletNode(ctx, "pcm-recorder");
  const sink = ctx.createGain();
  sink.gain.value = 0;
  src.connect(recNode).connect(sink).connect(ctx.destination);

  playerNode = new AudioWorkletNode(ctx, "pcm-player", { outputChannelCount: [1] });
  playerNode.connect(ctx.destination);
  playerNode.port.onmessage = (e) => {
    const d = e.data;
    if (d.type === "stopped") send({ type: "playback_stopped", item_id: d.itemId, played_ms: d.playedMs });
    else if (d.type === "playing") setSpeaking(true);
    else if (d.type === "done") {
      setSpeaking(false);
      send({ type: "playback_done", item_id: d.itemId });
    }
  };

  const proto = location.protocol === "https:" ? "wss://" : "ws://";
  ws = new WebSocket(proto + location.host + "/ws");
  ws.binaryType = "arraybuffer";
  ws.onopen = () => setState("连接中…");
  ws.onmessage = (e) => {
    if (typeof e.data === "string") handleEvent(JSON.parse(e.data));
    else playerNode.port.postMessage({ type: "audio", buffer: e.data }, [e.data]);
  };
  ws.onclose = () => stop(false);
  recNode.port.onmessage = (e) => {
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(e.data);
  };

  active = true;
  orb.classList.add("active");
  orbLabel.textContent = "结束对话";
}

function stop(sendStop = true) {
  if (!active) return;
  active = false;
  if (sendStop) send({ type: "stop" });
  if (ws && ws.readyState <= WebSocket.OPEN) ws.close();
  ws = null;
  if (stream) stream.getTracks().forEach((t) => t.stop());
  stream = null;
  if (ctx) ctx.close();
  ctx = null;
  recNode = playerNode = null;
  orb.classList.remove("active", "speaking", "listening-user");
  orbLabel.textContent = "开始对话";
  if (!stateEl.textContent.includes("休眠")) setState(STATE_TEXT.stopped);
  setTimeout(loadMemory, 4000); // summary is written after the conversation ends
}

orb.addEventListener("click", async () => {
  if (active) return stop();
  try {
    await start();
  } catch (err) {
    addMsg("error", `无法启动：${err.message}`);
    stop(false);
  }
});

$("text-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("text");
  const text = input.value.trim();
  if (!text) return;
  if (!active) {
    try {
      await start();
      await new Promise((resolve) => setTimeout(resolve, 800));
    } catch (err) {
      addMsg("error", `无法启动：${err.message}`);
      return;
    }
  }
  addMsg("user", text);
  send({ type: "text", text });
  input.value = "";
});

async function loadHealth() {
  try {
    const h = await (await fetch("/api/health")).json();
    const ha =
      h.home_assistant === "ok" ? "HA 已连接" : h.home_assistant === "not_configured" ? "HA 未配置" : `HA：${h.home_assistant}`;
    $("health").textContent = `${h.model} · ${ha}${h.openai_key ? "" : " · 缺少 OpenAI key"}`;
  } catch {
    $("health").textContent = "网关不可用";
  }
}

async function loadMemory() {
  try {
    const m = await (await fetch("/api/memory")).json();
    const facts = m.facts.map((f) => `<li>${f.id}. ${escapeHtml(f.text)}</li>`).join("");
    const sums = m.recent_summaries.slice(-5).map((s) => `<li>${escapeHtml(s.summary)}</li>`).join("");
    $("memory").innerHTML =
      `<div>偏好与事实：</div><ul>${facts || "<li>暂无</li>"}</ul>` +
      `<div>最近对话：</div><ul>${sums || "<li>暂无</li>"}</ul>`;
  } catch {
    $("memory").textContent = "读取失败";
  }
}

function escapeHtml(s) {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}

loadHealth();
loadMemory();
