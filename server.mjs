
import express from "express";
import streamHandler from "./api/stream.mjs";

const app = express();

app.disable("x-powered-by");

app.get("/", (req, res) => {
  res.json({
    app: "Zytan Music Stream",
    status: "online",
    version: "1.0.0"
  });
});

app.get("/health", (req, res) => {
  res.status(200).json({
    status: "online",
    service: "Zytan Node Stream"
  });
});

app.get("/stream-node", async (req, res) => {
  try {
    await streamHandler(req, res);
  } catch (error) {
    console.error("Stream handler error:", error);

    if (!res.headersSent) {
      res.status(500).json({
        status: "error",
        error: String(error.message || error)
      });
    }
  }
});

const PORT = process.env.PORT || 5000;

app.listen(PORT, "0.0.0.0", () => {
  console.log(`Zytan Music Stream running on port ${PORT}`);
});
