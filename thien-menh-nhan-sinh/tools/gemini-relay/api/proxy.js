// Relay Gemini: nhận request từ bot, chuyển tiếp tới Google từ vùng Singapore (sin1).
// Chỉ cho phép đúng endpoint generateContent để không bị lạm dụng làm proxy mở.
module.exports = async (req, res) => {
  if (req.method !== "POST") {
    res.status(405).json({ error: "method not allowed" });
    return;
  }
  const path = String(req.query.path || "");
  if (!/^models\/[A-Za-z0-9._-]+:generateContent$/.test(path)) {
    res.status(404).json({ error: "not found" });
    return;
  }
  const key = req.headers["x-goog-api-key"] || "";
  if (!key) {
    res.status(401).json({ error: "missing x-goog-api-key" });
    return;
  }
  try {
    const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/${path}`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-goog-api-key": key },
      body: JSON.stringify(req.body),
    });
    const text = await r.text();
    res.status(r.status);
    res.setHeader("content-type", r.headers.get("content-type") || "application/json");
    res.send(text);
  } catch (e) {
    res.status(502).json({ error: "relay error: " + (e && e.name ? e.name : "unknown") });
  }
};
