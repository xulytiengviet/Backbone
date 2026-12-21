"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const endpoint = location.protocol === "http:" && ["127.0.0.1","localhost"].includes(location.hostname)
    ? location.origin : "http://127.0.0.1:8765";
  const pairingCode = new URLSearchParams(location.hash.slice(1)).get("pair");
  if (pairingCode) history.replaceState(null, "", location.pathname + location.search);
  const sampleText = "Xin chào, đây là thử nghiệm giọng đọc tiếng Việt.";
  let client = null, pending = null, objectURL = null, connecting = false, mode = null, maxChars = 240, jobs = false;

  const feedback = (id, text, error = false) => {
    $(id).textContent = text;
    $(id).dataset.error = String(error);
  };
  const badge = (state, text) => {
    const dot = document.createElement("span");
    $("runtime-badge").replaceChildren(dot, document.createTextNode(text));
    $("runtime-badge").dataset.state = state;
  };
  function updateControls() {
    $("connect").disabled = connecting || !!client;
    $("disconnect").disabled = !client || !!pending;
    $("token").disabled = connecting || !!client;
    $("voice").disabled = !client || !!pending;
    $("generate").disabled = !client || !!pending || !$("text").value.trim();
    $("cancel").disabled = !pending;
    $("download").disabled = !objectURL;
    $("stop-audio").disabled = !objectURL;
  }
  function count() {
    $("count").textContent = [...$("text").value].length + "/" + maxChars;
    updateControls();
  }
  function removeOutput() {
    const audio = $("result-audio");
    audio.pause(); audio.removeAttribute("src"); audio.load();
    if (objectURL) URL.revokeObjectURL(objectURL);
    objectURL = null;
    $("output-info").textContent = "Chưa có audio";
    updateControls();
  }
  const userError = error => {
    if (error.status === 401) return "Token không đúng hoặc dịch vụ đã khởi động lại.";
    if (error.status === 403) return "Origin chưa được cho phép. Hãy chạy lệnh có --allow-origin trong hướng dẫn.";
    if (error.status === 429) return "Runtime đang xử lý một yêu cầu khác. Hãy đợi và thử lại.";
    if (error.code === "ABORTED") return "Đã yêu cầu hủy hoặc hết thời gian; đoạn inference đang chạy có thể cần hoàn tất.";
    if (error.code === "NETWORK_ERROR") return "Không kết nối được. Kiểm tra dịch vụ localhost, token, --allow-origin và quyền truy cập mạng cục bộ. Nếu bị chặn, dùng demo nội bộ.";
    return error.message || "Không thể hoàn thành yêu cầu.";
  };
  async function connectWithToken(token) {
    if (typeof BackboneTTS === "undefined") throw Error("Không tải được backbone.js.");
    const next = BackboneTTS.create({endpoint, token, timeoutMs: 180000});
    const info = await next.ready({timeoutMs: 12000});
    const voices = await next.voices({timeoutMs: 12000});
    const caps = await next.capabilities().catch(() => null);
    jobs = caps?.jobs === true; maxChars = jobs ? caps.max_document_chars : info.max_text_chars || 240;
    $("text").maxLength = maxChars; count();
    if (!voices.length) throw Error("Runtime không trả về giọng preset.");
    $("voice").replaceChildren(...voices.map(v => new Option(v.name, v.id, !!v.default, !!v.default)));
    client = next; mode = info.model_mode;
    $("token").value = "";
    const name = mode === "backbone-t5" ? "Hybrid" : mode;
    badge("ready", "Đã kết nối");
    feedback("connection-status", name + " · " + voices.length + " giọng · " + info.sample_rate + " Hz · chế độ nghiên cứu");
    feedback("generation-status", "Sẵn sàng. Chọn giọng và nhấn Tạo audio WAV.");
  }
  $("connect").addEventListener("click", async () => {
    if (connecting || client) return;
    const token = $("token").value.trim();
    if (!token) { feedback("connection-status", "Hãy nhập token phiên làm việc.", true); $("token").focus(); return; }
    connecting = true; updateControls(); badge("busy", "Đang kết nối");
    feedback("connection-status", "Kiểm tra runtime và danh sách giọng...");
    try { await connectWithToken(token); }
    catch (error) { badge("error", "Chưa kết nối"); feedback("connection-status", userError(error), true); }
    finally { connecting = false; updateControls(); }
  });
  async function autoPair(code) {
    if (!/^[A-Za-z0-9_-]{40,64}$/.test(code)) {
      feedback("connection-status", "Mã ghép nối không hợp lệ. Mở lại Studio từ Backbone Connect.", true);return;
    }
    connecting = true; updateControls(); badge("busy", "Đang ghép nối");
    feedback("connection-status", "Đang tự kết nối Backbone Connect...");
    const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),30000);
    try {
      const response=await fetch(endpoint+"/v1/pair",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({code}),signal:controller.signal,credentials:"omit",cache:"no-store",redirect:"error"});
      if (!response.ok) throw Error("Pairing expired");
      const data=await response.json();
      if(data.api_version!==1||typeof data.token!=="string"||!/^[A-Za-z0-9._~-]{32,256}$/.test(data.token))throw Error("Invalid pairing response");
      await connectWithToken(data.token);
    } catch (_) {
      badge("error","Chưa kết nối");
      feedback("connection-status","Không ghép nối được. Hãy dùng nút Mở website trong Backbone Connect để thử lại; nếu trình duyệt chặn localhost, chọn Mở bản nội bộ.",true);
    } finally {clearTimeout(timer);connecting=false;updateControls();}
  }
  $("disconnect").addEventListener("click", () => {
    if (pending) return;
    client?.stop(); client = null; mode = null;
    $("voice").replaceChildren(new Option("Kết nối Backbone để chọn giọng", ""));
    badge("offline", "Chưa kết nối"); 
    feedback("connection-status", "Đã ngắt. Mở lại Studio từ Backbone Connect để kết nối.");
    feedback("generation-status", "Kết nối Backbone để tạo audio mới.");
    updateControls();
  });
  $("generate").addEventListener("click", async () => {
    if (!client || pending) return;
    const text = $("text").value.trim();
    if (!text || [...text].length > maxChars) {
      feedback("generation-status", "Văn bản cần từ 1 đến " + maxChars + " ký tự.", true); return;
    }
    removeOutput(); $("sample-audio").pause();
    const task = pending = new AbortController();
    updateControls(); badge("busy", "Đang tổng hợp");
    feedback("generation-status", "Runtime đang tổng hợp giọng trên CPU...");
    try {
      const method = jobs ? client.synthesizeDocument : client.synthesize;
      const wav = await method(text, {voice: $("voice").value, signal: task.signal, onProgress: j => feedback("generation-status", "Đang xử lý: " + (j.completed ?? 0) + "/" + (j.total ?? 0) + " đoạn")});
      if (task.signal.aborted || pending !== task) return;
      objectURL = URL.createObjectURL(wav);
      $("result-audio").src = objectURL;
      $("output-info").textContent = Math.round(wav.size / 1024) + " KB · WAV";
      feedback("generation-status", "Hoàn tất. Nhấn Play để nghe kết quả hoặc tải WAV.");
    } catch (error) { feedback("generation-status", userError(error), true); }
    finally { if (pending === task) { pending = null; badge("ready", "Đã kết nối"); updateControls(); } }
  });
  $("cancel").addEventListener("click", () => pending?.abort());
  $("download").addEventListener("click", () => {
    if (!objectURL) return;
    const a = document.createElement("a");
    a.href = objectURL; a.download = "backbone-tts.wav"; a.click();
  });
  $("stop-audio").addEventListener("click", () => {
    const audio = $("result-audio"); audio.pause();
    if (Number.isFinite(audio.duration)) audio.currentTime = 0;
  });
  $("result-audio").addEventListener("loadedmetadata", () => {
    const duration = $("result-audio").duration;
    if (objectURL && Number.isFinite(duration))
      $("output-info").textContent = duration.toFixed(2).replace(".", ",") + " s · 48 kHz WAV";
  });
  $("sample-audio").addEventListener("play", () => $("result-audio").pause());
  $("result-audio").addEventListener("play", () => $("sample-audio").pause());
  $("text").addEventListener("input", count);
  $("example").addEventListener("click", () => { $("text").value = sampleText; count(); $("text").focus(); });
  $("clear").addEventListener("click", () => { $("text").value = ""; count(); $("text").focus(); });

  async function copy(btn, text) {
    const original = btn.textContent;
    try { await navigator.clipboard.writeText(text); btn.textContent = "Đã chép"; }
    catch (_) { btn.textContent = "Không chép được"; }
    setTimeout(() => { btn.textContent = original; }, 1600);
  }
  document.querySelectorAll("[data-copy]").forEach(btn =>
    btn.addEventListener("click", () => copy(btn, btn.dataset.copy)));
  $("copy-sdk").addEventListener("click", () => copy($("copy-sdk"), $("sdk-code").textContent));

  fetch("./site/sample.json").then(r => {
    if (!r.ok) throw Error("Sample data missing"); return r.json();
  }).then(data => {
    if (!Array.isArray(data.bars)) throw Error("Sample waveform missing");
    const bars = data.bars.map(value => {
      const bar = document.createElement("i");
      bar.style.height = (4 + Math.max(0, Math.min(1, value)) * 92) + "%";
      return bar;
    });
    $("waveform").replaceChildren(...bars);
  }).catch(() => { $("waveform").hidden = true; });
  window.addEventListener("pagehide", () => {
    pending?.abort(); client?.stop(); client = null; removeOutput();
  });
  count();
  if(pairingCode) autoPair(pairingCode);
})();
