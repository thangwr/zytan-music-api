
import { Innertube, Platform } from "youtubei.js";

// Cho phép youtubei.js thực thi player script bằng Node.js
Platform.shim.eval = async (data) => {
  return new Function(data.output)();
};

let clientPromise;

async function getClient() {
  if (!clientPromise) {
    clientPromise = Innertube.create({
      lang: "vi",
      location: "VN"
    });
  }

  return clientPromise;
}

export default async function handler(req, res) {
  if (req.method !== "GET") {
    return res.status(405).json({
      error: "Method not allowed"
    });
  }

  const url = new URL(
    req.url,
    `https://${req.headers.host || "localhost"}`
  );

  const videoId = url.searchParams.get("videoId") || "";

  if (!/^[A-Za-z0-9_-]{11}$/.test(videoId)) {
    return res.status(400).json({
      error: "Invalid videoId"
    });
  }

  try {
    const yt = await getClient();

    const info = await yt.getBasicInfo(videoId);

    const format = info.chooseFormat({
      type: "audio",
      quality: "best"
    });

    if (!format) {
      throw new Error("No audio format available");
    }

    const audioUrl = await format.decipher(
      yt.session.player
    );

    return res.status(200).json({
      status: "success",
      title: info.basic_info?.title || null,
      artist: info.basic_info?.author || null,
      videoId,
      url: audioUrl,
      format_id: format.itag || null,
      mime_type: format.mime_type || null,
      bitrate: format.bitrate || null
    });

  } catch (error) {
    console.error("Zytan Node Stream Error:", error);

    return res.status(502).json({
      status: "error",
      error: String(error.message || error).slice(0, 1000)
    });
  }
}
