
import express from "express";
import streamHandler from "./api/stream.mjs";

const app = express();

app.get("/", (req, res) => {
  res.json({
    app: "Zytan Music Stream",
    status: "online"
  });
});

app.get("/health", (req, res) => {
  res.json({
    status: "online",
    service: "Zytan Node Stream"
  });
});

app.get("/stream-node", (req, res) => {
  return streamHandler(req, res);
});

const port = process.env.PORT || 3000;

app.listen(port, "0.0.0.0", () => {
  console.log(`Zytan Stream running on port ${port}`);
});
