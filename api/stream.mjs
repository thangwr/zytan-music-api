
import { Innertube, Platform } from "youtubei.js";

// JavaScript interpreter dùng để giải mã player script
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

function getAudioFormats(info) {
  const streaming = info?.streaming_data;

  if (!streaming) return [];

  return [
    ...(streaming.adaptive_formats || []),
    ...(streaming.formats || [])
  ].filter(format => {
    return (
      format.has_audio === true ||
      String(format.mime_type || "").startsWith("audio/")
    );
  });
}

export default async function handler(req, res) {
  if (req.method !== "GET") {
    return res.status(405).json({
      status: "error",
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
      status: "error",
      error: "Invalid videoId"
    });
  }

  try {
    const yt = await getClient();

    const clients = [
      "ANDROID",
      "TV_EMBEDDED",
      "WEB",
      "YTMUSIC"
    ];

    let info = null;
    let selectedFormat = null;
    let selectedClient = null;
    const attempts = [];

    for (const client of clients) {
      try {
        console.log("Trying YouTube client:", client);

        const result = await yt.getBasicInfo(videoId, {
          client
        });

        const formats = getAudioFormats(result);

        console.log(
          `Client ${client}: ${formats.length} audio formats`
        );

        attempts.push({
          client,
          audio_formats: formats.length,
          streaming_data: !!result.streaming_data,
          playability_status:
            result.playability_status?.status || null
        });

        if (!info) {
          info = result;
        }

        if (formats.length > 0) {
          const format = result.chooseFormat({
            type: "audio",
            quality: "best"
          });

          if (format) {
            info = result;
            selectedFormat = format;
            selectedClient = client;
            break;
          }
        }
      } catch (error) {
        console.error(
          `YouTube client ${client} failed:`,
          error.message
        );

        attempts.push({
          client,
          error: String(error.message || error).slice(0, 300)
        });
      }
    }

    // Không có dữ liệu âm thanh từ bất kỳ client nào
    if (!selectedFormat) {
      return res.status(502).json({
        status: "error",
        error: "Streaming data not available",
        videoId,
        title: info?.basic_info?.title || null,
        playability_status:
          info?.playability_status?.status || null,
        reason:
          info?.playability_status?.reason || null,
        attempts
      });
    }

    // Giải mã URL âm thanh
    const audioUrl = await selectedFormat.decipher(
      yt.session.player
    );

    if (!audioUrl) {
      throw new Error("Unable to decipher audio URL");
    }

    return res.status(200).json({
      status: "success",
      title: info.basic_info?.title || null,
      artist: info.basic_info?.author || null,
      videoId,
      url: audioUrl,
      client: selectedClient,
      format_id: selectedFormat.itag || null,
      mime_type: selectedFormat.mime_type || null,
      bitrate: selectedFormat.bitrate || null
    });

  } catch (error) {
    console.error("Zytan Node Stream Error:", error);

    return res.status(502).json({
      status: "error",
      error: String(error.message || error).slice(0, 1000)
    });
  }
}
