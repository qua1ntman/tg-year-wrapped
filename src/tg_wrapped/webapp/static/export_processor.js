/* Client-side streaming Telegram Desktop JSON filter & pure-JS ZIP (DEFLATE/CRC32) builder.
 * Runs completely locally in the browser (and is also testable directly in Node.js).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.TGExportProcessor = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const EXCLUDED_CHAT_TYPES = new Set([
    "private_channel",
    "public_channel",
    "bot_chat",
    "channel",
    "bot",
  ]);

  const SLIM_MESSAGE_KEYS = [
    "id",
    "type",
    "date",
    "date_unixtime",
    "from",
    "from_id",
    "actor",
    "actor_id",
    "action",
    "text",
    "text_entities",
    "media_type",
    "duration_seconds",
    "sticker_emoji",
    "mime_type",
    "poll",
    "forwarded_from",
    "reply_to_message_id",
    "edited",
    "edited_unixtime",
    "reactions",
  ];

  // Precomputed IEEE 802.3 CRC-32 table
  const CRC_TABLE = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let j = 0; j < 8; j++) {
      c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    }
    CRC_TABLE[i] = c >>> 0;
  }

  function crc32(bytes) {
    let crc = 0xffffffff;
    for (let i = 0; i < bytes.length; i++) {
      crc = CRC_TABLE[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
    }
    return (crc ^ 0xffffffff) >>> 0;
  }

  function getDosDateTime(dateObj) {
    const d = dateObj || new Date();
    const year = Math.max(1980, Math.min(2107, d.getFullYear()));
    const dosDate = ((year - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
    const dosTime = (d.getHours() << 11) | (d.getMinutes() << 5) | Math.floor(d.getSeconds() / 2);
    return { dosDate, dosTime };
  }

  async function deflateRaw(bytes) {
    if (typeof CompressionStream === "undefined") {
      return null;
    }
    try {
      const cs = new CompressionStream("deflate-raw");
      const writer = cs.writable.getWriter();
      const writePromise = writer.write(bytes).then(() => writer.close());
      const reader = cs.readable.getReader();
      const chunks = [];
      let total = 0;
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        chunks.push(value);
        total += value.byteLength;
      }
      await writePromise;
      const out = new Uint8Array(total);
      let offset = 0;
      for (const ch of chunks) {
        out.set(ch, offset);
        offset += ch.byteLength;
      }
      return out;
    } catch (_err) {
      return null;
    }
  }

  /**
   * Build a standard single-file PKZIP archive in memory using DEFLATE (or STORE fallback).
   */
  async function buildZipArchive(filename, dataBytes) {
    const encoder = new TextEncoder();
    const nameBytes = encoder.encode(filename);
    const uncompressed = dataBytes instanceof Uint8Array ? dataBytes : new Uint8Array(dataBytes);
    const checksum = crc32(uncompressed);

    let payload = await deflateRaw(uncompressed);
    let method = 8; // DEFLATE
    if (!payload || payload.byteLength >= uncompressed.byteLength) {
      payload = uncompressed;
      method = 0; // STORE
    }

    const { dosDate, dosTime } = getDosDateTime(new Date());
    const localHeaderSize = 30 + nameBytes.byteLength;
    const centralHeaderSize = 46 + nameBytes.byteLength;
    const eocdSize = 22;
    const totalSize = localHeaderSize + payload.byteLength + centralHeaderSize + eocdSize;

    const out = new Uint8Array(totalSize);
    const view = new DataView(out.buffer);
    let pos = 0;

    // Local file header
    view.setUint32(pos, 0x04034b50, true); pos += 4;
    view.setUint16(pos, 20, true); pos += 2;            // version needed (2.0)
    view.setUint16(pos, 0x0800, true); pos += 2;        // UTF-8 flag
    view.setUint16(pos, method, true); pos += 2;        // compression method
    view.setUint16(pos, dosTime, true); pos += 2;
    view.setUint16(pos, dosDate, true); pos += 2;
    view.setUint32(pos, checksum, true); pos += 4;
    view.setUint32(pos, payload.byteLength, true); pos += 4;
    view.setUint32(pos, uncompressed.byteLength, true); pos += 4;
    view.setUint16(pos, nameBytes.byteLength, true); pos += 2;
    view.setUint16(pos, 0, true); pos += 2;             // extra len
    out.set(nameBytes, pos); pos += nameBytes.byteLength;

    // File data
    out.set(payload, pos); pos += payload.byteLength;

    // Central directory header
    const cdOffset = pos;
    view.setUint32(pos, 0x02014b50, true); pos += 4;
    view.setUint16(pos, 20, true); pos += 2;            // version made by
    view.setUint16(pos, 20, true); pos += 2;            // version needed
    view.setUint16(pos, 0x0800, true); pos += 2;        // UTF-8 flag
    view.setUint16(pos, method, true); pos += 2;
    view.setUint16(pos, dosTime, true); pos += 2;
    view.setUint16(pos, dosDate, true); pos += 2;
    view.setUint32(pos, checksum, true); pos += 4;
    view.setUint32(pos, payload.byteLength, true); pos += 4;
    view.setUint32(pos, uncompressed.byteLength, true); pos += 4;
    view.setUint16(pos, nameBytes.byteLength, true); pos += 2;
    view.setUint16(pos, 0, true); pos += 2;             // extra len
    view.setUint16(pos, 0, true); pos += 2;             // comment len
    view.setUint16(pos, 0, true); pos += 2;             // disk number start
    view.setUint16(pos, 0, true); pos += 2;             // internal attrs
    view.setUint32(pos, 0, true); pos += 4;             // external attrs
    view.setUint32(pos, 0, true); pos += 4;             // relative offset of local header
    out.set(nameBytes, pos); pos += nameBytes.byteLength;

    // End of central directory record
    view.setUint32(pos, 0x06054b50, true); pos += 4;
    view.setUint16(pos, 0, true); pos += 2;             // disk num
    view.setUint16(pos, 0, true); pos += 2;             // cd start disk
    view.setUint16(pos, 1, true); pos += 2;             // entries on disk
    view.setUint16(pos, 1, true); pos += 2;             // total entries
    view.setUint32(pos, centralHeaderSize, true); pos += 4;
    view.setUint32(pos, cdOffset, true); pos += 4;
    view.setUint16(pos, 0, true); pos += 2;             // comment len

    return { zipBytes: out, method, crc32: checksum };
  }

  function extractMessageYear(msg) {
    if (msg && typeof msg.date === "string" && msg.date.length >= 4) {
      const y = Number.parseInt(msg.date.slice(0, 4), 10);
      if (Number.isFinite(y) && y >= 2013 && y <= 2100) {
        return y;
      }
    }
    if (msg && msg.date_unixtime !== undefined && msg.date_unixtime !== null) {
      const sec = Number.parseInt(String(msg.date_unixtime), 10);
      if (Number.isFinite(sec) && sec > 0) {
        const y = new Date(sec * 1000).getUTCFullYear();
        if (y >= 2013 && y <= 2100) {
          return y;
        }
      }
    }
    return null;
  }

  function slimMessage(msg) {
    const out = {};
    for (const k of SLIM_MESSAGE_KEYS) {
      if (msg[k] !== undefined && msg[k] !== null && msg[k] !== "") {
        out[k] = msg[k];
      }
    }
    if (msg.text === "" && out.text === undefined) {
      out.text = "";
    }
    if (msg.photo) {
      out.photo = "1";
    }
    if (msg.file) {
      out.file = "1";
    }
    return out;
  }

  function normalizeActorId(raw) {
    if (raw === undefined || raw === null) return null;
    if (typeof raw === "number") return `user${raw}`;
    const s = String(raw).trim();
    if (!s) return null;
    return /^\d+$/.test(s) ? `user${s}` : s;
  }

  async function* chunkIteratorFromSource(source) {
    if (source && typeof source.getReader === "function") {
      const reader = source.getReader();
      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          yield value;
        }
      } finally {
        reader.releaseLock();
      }
      return;
    }
    if (source && typeof source[Symbol.asyncIterator] === "function") {
      for await (const chunk of source) {
        yield chunk;
      }
      return;
    }
    if (source && typeof source[Symbol.iterator] === "function") {
      for (const chunk of source) {
        yield chunk;
      }
    }
  }

  /**
   * Stream-parse a Telegram Desktop result.json and return a filtered JSON string + stats.
   * Handles both full account exports (chats.list[]) and single-chat exports (messages[]).
   */
  async function filterTelegramExportStream(source, options, onProgress) {
    const opts = options || {};
    const targetYear =
      opts.targetYear === null || opts.targetYear === undefined || opts.targetYear === ""
        ? null
        : Number.parseInt(String(opts.targetYear), 10);
    const excludeChannelsBots = opts.excludeChannelsBots !== false;
    const slimMode = opts.slimMode !== false;
    const totalBytes = Number(opts.totalBytes || 0);

    const decoder = new TextDecoder("utf-8");

    // Result containers
    let personalInfo = null;
    let isFullExport = false;
    let hasTopMessages = false;
    const keptChats = [];
    const singleMeta = { id: null, name: null, type: null };
    const singleMessages = [];
    const senderCounts = new Map();
    const yearCounts = {};

    let chatsScanned = 0;
    let chatsKept = 0;
    let messagesScanned = 0;
    let messagesKept = 0;
    let bytesProcessed = 0;
    let lastProgressAt = 0;

    // Context tracking for current chat in chats.list
    let curChatMeta = null;
    let curChatMessages = null;

    // Structural JSON stack: frames are { type: '{'|'[', state: 'key'|'colon'|'val'|'comma', key: string|null }
    const stack = [];
    let inString = false;
    let escaped = false;
    let readingKey = false;
    let keyBuf = "";

    // Raw value capture state
    // captureKind: null | 'personal_info' | 'chat_message' | 'single_message' | 'scalar'
    let captureKind = null;
    let captureDepth = 0;
    let captureBuf = "";
    let captureTargetField = null; // e.g. 'id' | 'name' | 'type'
    let captureTargetObj = null;   // 'chat' | 'single'

    function handleMessageObject(rawJson, targetArr, isSingleChat) {
      let msg;
      try {
        msg = JSON.parse(rawJson);
      } catch (_err) {
        return;
      }
      if (!msg || (msg.type !== "message" && msg.type !== "service")) {
        return;
      }
      if (msg.type === "service" && msg.action !== "phone_call") {
        return;
      }

      messagesScanned++;
      const yr = extractMessageYear(msg);
      if (yr !== null) {
        yearCounts[yr] = (yearCounts[yr] || 0) + 1;
      }

      if (targetYear !== null && yr !== targetYear) {
        return;
      }

      if (isSingleChat) {
        const sid = normalizeActorId(msg.from_id || msg.actor_id);
        if (sid) {
          const sname = String(msg.from || msg.actor || sid);
          const prev = senderCounts.get(sid);
          if (prev) {
            prev.count += 1;
          } else {
            senderCounts.set(sid, { id: sid, name: sname, count: 1 });
          }
        }
      }

      const finalMsg = slimMode ? slimMessage(msg) : msg;
      targetArr.push(finalMsg);
      messagesKept++;
    }

    function finishScalarCapture(rawValue) {
      let parsed;
      try {
        parsed = JSON.parse(rawValue);
      } catch (_err) {
        return;
      }
      const obj = captureTargetObj === "chat" ? curChatMeta : singleMeta;
      if (obj && captureTargetField) {
        obj[captureTargetField] = parsed;
      }
    }

    function finishComplexCapture() {
      const kind = captureKind;
      const buf = captureBuf;
      captureKind = null;
      captureBuf = "";
      captureDepth = 0;

      if (kind === "personal_info") {
        try {
          personalInfo = JSON.parse(buf);
        } catch (_err) {
          personalInfo = null;
        }
      } else if (kind === "chat_message" && curChatMessages) {
        handleMessageObject(buf, curChatMessages, false);
      } else if (kind === "single_message") {
        handleMessageObject(buf, singleMessages, true);
      }
    }

    function isPathChatsListItem() {
      // stack: [root{key:'chats'}, chats{key:'list'}, list[]]
      return (
        stack.length === 3 &&
        stack[0].type === "{" && stack[0].key === "chats" &&
        stack[1].type === "{" && stack[1].key === "list" &&
        stack[2].type === "["
      );
    }

    function isPathChatMessagesItem() {
      // stack: [root{key:'chats'}, chats{key:'list'}, list[], chat{key:'messages'}, messages[]]
      return (
        stack.length === 5 &&
        stack[0].type === "{" && stack[0].key === "chats" &&
        stack[1].type === "{" && stack[1].key === "list" &&
        stack[2].type === "[" &&
        stack[3].type === "{" && stack[3].key === "messages" &&
        stack[4].type === "["
      );
    }

    function isPathSingleMessagesItem() {
      // stack: [root{key:'messages'}, messages[]]
      return (
        stack.length === 2 &&
        stack[0].type === "{" && stack[0].key === "messages" &&
        stack[1].type === "["
      );
    }

    function markValueConsumed() {
      if (stack.length === 0) return;
      const parent = stack[stack.length - 1];
      if (parent.type === "{") {
        parent.state = "comma";
      } else if (parent.type === "[") {
        parent.state = "comma";
      }
    }

    function maybeStartCaptureOnContainer(ch) {
      if (ch === "{") {
        // personal_information at root
        if (stack.length === 1 && stack[0].type === "{" && stack[0].key === "personal_information") {
          captureKind = "personal_info";
          captureDepth = stack.length + 1;
          captureBuf = "{";
          return true;
        }
        // chat item inside chats.list[]
        if (isPathChatsListItem()) {
          isFullExport = true;
          chatsScanned++;
          curChatMeta = { id: null, name: null, type: null };
          curChatMessages = [];
          return false; // we descend into chat object rather than buffering whole chat
        }
        // message item inside chats.list[].messages[]
        if (isPathChatMessagesItem()) {
          const chatType = String((curChatMeta && curChatMeta.type) || "").toLowerCase();
          if (excludeChannelsBots && EXCLUDED_CHAT_TYPES.has(chatType)) {
            return false; // skip capturing messages in excluded channel/bot chats
          }
          captureKind = "chat_message";
          captureDepth = stack.length + 1;
          captureBuf = "{";
          return true;
        }
        // message item inside top-level messages[] (single-chat export)
        if (isPathSingleMessagesItem()) {
          hasTopMessages = true;
          captureKind = "single_message";
          captureDepth = stack.length + 1;
          captureBuf = "{";
          return true;
        }
      }
      return false;
    }

    function shouldCaptureScalarHere() {
      if (stack.length === 1 && stack[0].type === "{") {
        const k = stack[0].key;
        if (k === "id" || k === "name" || k === "type") {
          return { obj: "single", field: k };
        }
      }
      if (
        stack.length === 4 &&
        stack[0].type === "{" && stack[0].key === "chats" &&
        stack[1].type === "{" && stack[1].key === "list" &&
        stack[2].type === "[" &&
        stack[3].type === "{"
      ) {
        const k = stack[3].key;
        if (k === "id" || k === "name" || k === "type") {
          return { obj: "chat", field: k };
        }
      }
      return null;
    }

    function finalizeChatIfClosing() {
      if (
        curChatMeta !== null &&
        stack.length === 4 &&
        stack[0].type === "{" && stack[0].key === "chats" &&
        stack[1].type === "{" && stack[1].key === "list" &&
        stack[2].type === "[" &&
        stack[3].type === "{"
      ) {
        const chatType = String(curChatMeta.type || "").toLowerCase();
        const excluded = excludeChannelsBots && EXCLUDED_CHAT_TYPES.has(chatType);
        if (!excluded && curChatMessages && curChatMessages.length > 0) {
          keptChats.push({
            name: curChatMeta.name,
            type: curChatMeta.type,
            id: curChatMeta.id,
            messages: curChatMessages,
          });
          chatsKept++;
        }
        curChatMeta = null;
        curChatMessages = null;
      }
    }

    function processTextChunk(text) {
      const len = text.length;
      for (let i = 0; i < len; i++) {
        const ch = text[i];

        // Fast path: capturing a raw complex value (personal_information or message object)
        if (captureKind !== null && captureKind !== "scalar") {
          captureBuf += ch;
          if (inString) {
            if (escaped) {
              escaped = false;
            } else if (ch === "\\") {
              escaped = true;
            } else if (ch === '"') {
              inString = false;
            }
          } else {
            if (ch === '"') {
              inString = true;
            } else if (ch === "{" || ch === "[") {
              stack.push({ type: ch, state: ch === "{" ? "key" : "val", key: null });
            } else if (ch === "}" || ch === "]") {
              const curDepth = stack.length;
              stack.pop();
              if (curDepth === captureDepth) {
                finishComplexCapture();
                markValueConsumed();
              }
            }
          }
          continue;
        }

        // Fast path: capturing a scalar metadata value (id / name / type)
        if (captureKind === "scalar") {
          if (inString) {
            captureBuf += ch;
            if (escaped) {
              escaped = false;
            } else if (ch === "\\") {
              escaped = true;
            } else if (ch === '"') {
              inString = false;
              finishScalarCapture(captureBuf);
              captureKind = null;
              captureBuf = "";
              captureTargetField = null;
              captureTargetObj = null;
              markValueConsumed();
            }
          } else {
            if (ch === "," || ch === "}" || ch === "]" || ch === " " || ch === "\n" || ch === "\r" || ch === "\t") {
              finishScalarCapture(captureBuf);
              captureKind = null;
              captureBuf = "";
              captureTargetField = null;
              captureTargetObj = null;
              markValueConsumed();
              // Re-process delimiter
              if (ch === "}" || ch === "]") {
                finalizeChatIfClosing();
                stack.pop();
                markValueConsumed();
              } else if (ch === ",") {
                const top = stack[stack.length - 1];
                if (top) top.state = top.type === "{" ? "key" : "val";
              }
            } else {
              captureBuf += ch;
            }
          }
          continue;
        }

        // Normal streaming JSON traversal
        if (inString) {
          if (escaped) {
            escaped = false;
            if (readingKey) keyBuf += "\\" + ch;
          } else if (ch === "\\") {
            escaped = true;
          } else if (ch === '"') {
            inString = false;
            if (readingKey) {
              readingKey = false;
              const top = stack[stack.length - 1];
              if (top) {
                try {
                  top.key = JSON.parse('"' + keyBuf + '"');
                } catch (_err) {
                  top.key = keyBuf;
                }
                top.state = "colon";
              }
              keyBuf = "";
            } else {
              markValueConsumed();
            }
          } else if (readingKey) {
            keyBuf += ch;
          }
          continue;
        }

        // Outside string
        if (ch === " " || ch === "\n" || ch === "\r" || ch === "\t") {
          continue;
        }

        if (ch === '"') {
          const top = stack[stack.length - 1];
          if (top && top.type === "{" && top.state === "key") {
            inString = true;
            readingKey = true;
            keyBuf = "";
          } else {
            const scalarTarget = shouldCaptureScalarHere();
            if (scalarTarget) {
              captureKind = "scalar";
              captureTargetObj = scalarTarget.obj;
              captureTargetField = scalarTarget.field;
              captureBuf = '"';
              inString = true;
            } else {
              inString = true;
            }
          }
          continue;
        }

        if (ch === ":") {
          const top = stack[stack.length - 1];
          if (top && top.type === "{") top.state = "val";
          continue;
        }

        if (ch === ",") {
          const top = stack[stack.length - 1];
          if (top) {
            top.state = top.type === "{" ? "key" : "val";
            if (top.type === "{") top.key = null;
          }
          continue;
        }

        if (ch === "{") {
          const started = maybeStartCaptureOnContainer("{");
          stack.push({ type: "{", state: "key", key: null });
          if (started) {
            // captureDepth already equals stack.length
            continue;
          }
          continue;
        }

        if (ch === "[") {
          if (stack.length === 1 && stack[0].type === "{" && stack[0].key === "messages") {
            hasTopMessages = true;
          }
          if (
            stack.length === 2 &&
            stack[0].type === "{" && stack[0].key === "chats" &&
            stack[1].type === "{" && stack[1].key === "list"
          ) {
            isFullExport = true;
          }
          stack.push({ type: "[", state: "val", key: null });
          continue;
        }

        if (ch === "}" || ch === "]") {
          finalizeChatIfClosing();
          stack.pop();
          markValueConsumed();
          continue;
        }

        // Unquoted scalar (number, true, false, null)
        const scalarTarget = shouldCaptureScalarHere();
        if (scalarTarget) {
          captureKind = "scalar";
          captureTargetObj = scalarTarget.obj;
          captureTargetField = scalarTarget.field;
          captureBuf = ch;
        }
      }
    }

    for await (const rawChunk of chunkIteratorFromSource(source)) {
      const chunkBytes = rawChunk instanceof Uint8Array ? rawChunk : new Uint8Array(rawChunk);
      bytesProcessed += chunkBytes.byteLength;
      processTextChunk(decoder.decode(chunkBytes, { stream: true }));

      const now = Date.now();
      if (onProgress && now - lastProgressAt >= 120) {
        lastProgressAt = now;
        onProgress({
          bytesProcessed,
          totalBytes,
          percent: totalBytes > 0 ? Math.min(99, Math.round((bytesProcessed / totalBytes) * 100)) : 0,
          chatsScanned,
          chatsKept,
          messagesScanned,
          messagesKept,
        });
      }
    }
    processTextChunk(decoder.decode());

    if (!isFullExport && !hasTopMessages) {
      throw new Error(
        "Не найдены разделы chats или messages. Убедись, что выбран файл result.json из Telegram Desktop (формат JSON)."
      );
    }

    let outputObj;
    let ownerId = null;
    let ownerName = null;
    let candidateSenders = [];

    if (isFullExport) {
      outputObj = {};
      if (personalInfo && typeof personalInfo === "object") {
        outputObj.personal_information = personalInfo;
        ownerId = normalizeActorId(personalInfo.user_id);
        const first = String(personalInfo.first_name || "").trim();
        const last = String(personalInfo.last_name || "").trim();
        ownerName = `${first} ${last}`.trim() || null;
      }
      outputObj.chats = { list: keptChats };
    } else {
      chatsScanned = 1;
      chatsKept = singleMessages.length > 0 ? 1 : 0;
      outputObj = {
        name: singleMeta.name || "Чат",
        type: singleMeta.type || "personal_chat",
        id: singleMeta.id !== null ? singleMeta.id : 1,
        messages: singleMessages,
      };
      candidateSenders = Array.from(senderCounts.values())
        .sort((a, b) => b.count - a.count)
        .slice(0, 6);
    }

    const filteredJson = JSON.stringify(outputObj);

    if (onProgress) {
      onProgress({
        bytesProcessed,
        totalBytes: totalBytes || bytesProcessed,
        percent: 100,
        chatsScanned,
        chatsKept,
        messagesScanned,
        messagesKept,
      });
    }

    return {
      filteredJson,
      stats: {
        originalBytes: bytesProcessed,
        filteredJsonBytes: 0, // filled by caller after UTF-8 encode
        chatsScanned,
        chatsKept,
        messagesScanned,
        messagesKept,
        yearCounts,
        isFullExport,
        ownerId,
        ownerName,
        candidateSenders,
      },
    };
  }

  /**
   * Read a browser File/Blob in chunks with universal WebView compatibility
   * (prefers slice().arrayBuffer() with UI yield, falls back to stream() or FileReader).
   */
  async function* fileToChunkIterable(file, chunkSize) {
    const step = Number(chunkSize || 1024 * 1024);
    const total = Number(file && file.size ? file.size : 0);

    if (file && typeof file.slice === "function" && total >= 0) {
      let sampleCanArrayBuffer = false;
      try {
        sampleCanArrayBuffer = typeof Blob !== "undefined" && typeof Blob.prototype.arrayBuffer === "function";
      } catch (_err) {
        sampleCanArrayBuffer = false;
      }
      if (sampleCanArrayBuffer) {
        for (let offset = 0; offset < total; offset += step) {
          const slice = file.slice(offset, Math.min(total, offset + step));
          const buf = await slice.arrayBuffer();
          yield new Uint8Array(buf);
          // Yield to event loop so progress bar repaints smoothly in WebView
          await new Promise((r) => setTimeout(r, 0));
        }
        return;
      }
      if (typeof FileReader !== "undefined") {
        for (let offset = 0; offset < total; offset += step) {
          const slice = file.slice(offset, Math.min(total, offset + step));
          const buf = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result);
            reader.onerror = () => reject(reader.error || new Error("Ошибка чтения файла."));
            reader.readAsArrayBuffer(slice);
          });
          yield new Uint8Array(buf);
          await new Promise((r) => setTimeout(r, 0));
        }
        return;
      }
    }

    if (file && typeof file.stream === "function") {
      yield* chunkIteratorFromSource(file.stream());
      return;
    }

    throw new Error("Браузер не поддерживает чтение выбранного файла.");
  }

  /**
   * High-level browser API: stream-filter a File object and compress it into a .zip Uint8Array.
   */
  async function processExportFile(file, options, onProgress) {
    const opts = Object.assign({ totalBytes: file.size }, options || {});
    const source = fileToChunkIterable(file, 1024 * 1024);
    const { filteredJson, stats } = await filterTelegramExportStream(source, opts, onProgress);

    const encoder = new TextEncoder();
    const jsonBytes = encoder.encode(filteredJson);
    const { zipBytes, method } = await buildZipArchive("result.json", jsonBytes);

    const yearTag =
      opts.targetYear === null || opts.targetYear === undefined || opts.targetYear === ""
        ? "all"
        : String(opts.targetYear);
    const zipFilename = `telegram_wrapped_${yearTag}.zip`;

    stats.filteredJsonBytes = jsonBytes.byteLength;
    stats.zipBytesLen = zipBytes.byteLength;
    stats.compressionMethod = method === 8 ? "deflate" : "store";
    stats.compressionRatio =
      zipBytes.byteLength > 0 ? Number((stats.originalBytes / zipBytes.byteLength).toFixed(1)) : 1;

    return {
      zipBytes,
      zipFilename,
      stats,
    };
  }

  /**
   * Stream-parse a Telegram Desktop result.json and invoke callbacks per chat (peak RAM = 1 chat).
   * callbacks: { onPersonalInfo(info), onChat(chatMeta, rawMessages), onProgress(progress) }
   */
  async function streamTelegramExportChats(source, options, callbacks) {
    const opts = options || {};
    const cbs = callbacks || {};
    const totalBytes = Number(opts.totalBytes || 0);
    const excludeChannelsBots = opts.excludeChannelsBots === true;
    const decoder = new TextDecoder("utf-8");

    let personalInfo = null;
    let isFullExport = false;
    let hasTopMessages = false;
    const singleMeta = { id: null, name: null, type: null };
    const singleMessages = [];

    let chatsScanned = 0;
    let messagesScanned = 0;
    let bytesProcessed = 0;
    let lastProgressAt = 0;

    let curChatMeta = null;
    let curChatMessages = null;

    const stack = [];
    let inString = false;
    let escaped = false;
    let readingKey = false;
    let keyBuf = "";

    let captureKind = null; // null | 'personal_info' | 'chat_message' | 'single_message' | 'scalar'
    let captureDepth = 0;
    let captureBuf = "";
    let captureTargetField = null;
    let captureTargetObj = null;

    function pushMessageObject(rawJson, targetArr) {
      let msg;
      try {
        msg = JSON.parse(rawJson);
      } catch (_err) {
        return;
      }
      if (!msg || (msg.type !== "message" && msg.type !== "service")) return;
      if (msg.type === "service" && msg.action !== "phone_call") return;
      messagesScanned++;
      targetArr.push(msg);
    }

    function finishScalarCapture(rawValue) {
      let parsed;
      try {
        parsed = JSON.parse(rawValue);
      } catch (_err) {
        return;
      }
      const obj = captureTargetObj === "chat" ? curChatMeta : singleMeta;
      if (obj && captureTargetField) {
        obj[captureTargetField] = parsed;
      }
    }

    async function finishComplexCapture() {
      const kind = captureKind;
      const buf = captureBuf;
      captureKind = null;
      captureBuf = "";
      captureDepth = 0;

      if (kind === "personal_info") {
        try {
          personalInfo = JSON.parse(buf);
        } catch (_err) {
          personalInfo = null;
        }
        if (cbs.onPersonalInfo && personalInfo) {
          await cbs.onPersonalInfo(personalInfo);
        }
      } else if (kind === "chat_message" && curChatMessages) {
        pushMessageObject(buf, curChatMessages);
      } else if (kind === "single_message") {
        pushMessageObject(buf, singleMessages);
      }
    }

    function isPathChatsListItem() {
      return (
        stack.length === 3 &&
        stack[0].type === "{" && stack[0].key === "chats" &&
        stack[1].type === "{" && stack[1].key === "list" &&
        stack[2].type === "["
      );
    }

    function isPathChatMessagesItem() {
      return (
        stack.length === 5 &&
        stack[0].type === "{" && stack[0].key === "chats" &&
        stack[1].type === "{" && stack[1].key === "list" &&
        stack[2].type === "[" &&
        stack[3].type === "{" && stack[3].key === "messages" &&
        stack[4].type === "["
      );
    }

    function isPathSingleMessagesItem() {
      return (
        stack.length === 2 &&
        stack[0].type === "{" && stack[0].key === "messages" &&
        stack[1].type === "["
      );
    }

    function markValueConsumed() {
      if (stack.length === 0) return;
      const parent = stack[stack.length - 1];
      if (parent.type === "{" || parent.type === "[") {
        parent.state = "comma";
      }
    }

    function maybeStartCaptureOnContainer(ch) {
      if (ch === "{") {
        if (stack.length === 1 && stack[0].type === "{" && stack[0].key === "personal_information") {
          captureKind = "personal_info";
          captureDepth = stack.length + 1;
          captureBuf = "{";
          return true;
        }
        if (isPathChatsListItem()) {
          isFullExport = true;
          chatsScanned++;
          curChatMeta = { id: null, name: null, type: null };
          curChatMessages = [];
          return false;
        }
        if (isPathChatMessagesItem()) {
          const chatType = String((curChatMeta && curChatMeta.type) || "").toLowerCase();
          if (excludeChannelsBots && EXCLUDED_CHAT_TYPES.has(chatType)) {
            return false;
          }
          captureKind = "chat_message";
          captureDepth = stack.length + 1;
          captureBuf = "{";
          return true;
        }
        if (isPathSingleMessagesItem()) {
          hasTopMessages = true;
          captureKind = "single_message";
          captureDepth = stack.length + 1;
          captureBuf = "{";
          return true;
        }
      }
      return false;
    }

    function shouldCaptureScalarHere() {
      if (stack.length === 1 && stack[0].type === "{") {
        const k = stack[0].key;
        if (k === "id" || k === "name" || k === "type") {
          return { obj: "single", field: k };
        }
      }
      if (
        stack.length === 4 &&
        stack[0].type === "{" && stack[0].key === "chats" &&
        stack[1].type === "{" && stack[1].key === "list" &&
        stack[2].type === "[" &&
        stack[3].type === "{"
      ) {
        const k = stack[3].key;
        if (k === "id" || k === "name" || k === "type") {
          return { obj: "chat", field: k };
        }
      }
      return null;
    }

    async function finalizeChatIfClosing() {
      if (
        curChatMeta !== null &&
        stack.length === 4 &&
        stack[0].type === "{" && stack[0].key === "chats" &&
        stack[1].type === "{" && stack[1].key === "list" &&
        stack[2].type === "[" &&
        stack[3].type === "{"
      ) {
        const meta = curChatMeta;
        const msgs = curChatMessages || [];
        curChatMeta = null;
        curChatMessages = null;
        const chatType = String(meta.type || "").toLowerCase();
        const excluded = excludeChannelsBots && EXCLUDED_CHAT_TYPES.has(chatType);
        if (!excluded && msgs.length > 0 && cbs.onChat) {
          await cbs.onChat(meta, msgs, false);
        }
      }
    }

    async function processTextChunk(text) {
      const len = text.length;
      for (let i = 0; i < len; i++) {
        const ch = text[i];

        if (captureKind !== null && captureKind !== "scalar") {
          captureBuf += ch;
          if (inString) {
            if (escaped) {
              escaped = false;
            } else if (ch === "\\") {
              escaped = true;
            } else if (ch === '"') {
              inString = false;
            }
          } else {
            if (ch === '"') {
              inString = true;
            } else if (ch === "{" || ch === "[") {
              stack.push({ type: ch, state: ch === "{" ? "key" : "val", key: null });
            } else if (ch === "}" || ch === "]") {
              const curDepth = stack.length;
              stack.pop();
              if (curDepth === captureDepth) {
                await finishComplexCapture();
                markValueConsumed();
              }
            }
          }
          continue;
        }

        if (captureKind === "scalar") {
          if (inString) {
            captureBuf += ch;
            if (escaped) {
              escaped = false;
            } else if (ch === "\\") {
              escaped = true;
            } else if (ch === '"') {
              inString = false;
              finishScalarCapture(captureBuf);
              captureKind = null;
              captureBuf = "";
              captureTargetField = null;
              captureTargetObj = null;
              markValueConsumed();
            }
          } else {
            if (ch === "," || ch === "}" || ch === "]" || ch === " " || ch === "\n" || ch === "\r" || ch === "\t") {
              finishScalarCapture(captureBuf);
              captureKind = null;
              captureBuf = "";
              captureTargetField = null;
              captureTargetObj = null;
              markValueConsumed();
              if (ch === "}" || ch === "]") {
                await finalizeChatIfClosing();
                stack.pop();
                markValueConsumed();
              } else if (ch === ",") {
                const top = stack[stack.length - 1];
                if (top) top.state = top.type === "{" ? "key" : "val";
              }
            } else {
              captureBuf += ch;
            }
          }
          continue;
        }

        if (inString) {
          if (escaped) {
            escaped = false;
            if (readingKey) keyBuf += "\\" + ch;
          } else if (ch === "\\") {
            escaped = true;
          } else if (ch === '"') {
            inString = false;
            if (readingKey) {
              readingKey = false;
              const top = stack[stack.length - 1];
              if (top) {
                try {
                  top.key = JSON.parse('"' + keyBuf + '"');
                } catch (_err) {
                  top.key = keyBuf;
                }
                top.state = "colon";
              }
              keyBuf = "";
            } else {
              markValueConsumed();
            }
          } else if (readingKey) {
            keyBuf += ch;
          }
          continue;
        }

        if (ch === " " || ch === "\n" || ch === "\r" || ch === "\t") continue;

        if (ch === '"') {
          const top = stack[stack.length - 1];
          if (top && top.type === "{" && top.state === "key") {
            inString = true;
            readingKey = true;
            keyBuf = "";
          } else {
            const scalarTarget = shouldCaptureScalarHere();
            if (scalarTarget) {
              captureKind = "scalar";
              captureTargetObj = scalarTarget.obj;
              captureTargetField = scalarTarget.field;
              captureBuf = '"';
              inString = true;
            } else {
              inString = true;
            }
          }
          continue;
        }

        if (ch === ":") {
          const top = stack[stack.length - 1];
          if (top && top.type === "{") top.state = "val";
          continue;
        }

        if (ch === ",") {
          const top = stack[stack.length - 1];
          if (top) {
            top.state = top.type === "{" ? "key" : "val";
            if (top.type === "{") top.key = null;
          }
          continue;
        }

        if (ch === "{") {
          maybeStartCaptureOnContainer("{");
          stack.push({ type: "{", state: "key", key: null });
          continue;
        }

        if (ch === "[") {
          if (stack.length === 1 && stack[0].type === "{" && stack[0].key === "messages") {
            hasTopMessages = true;
          }
          if (
            stack.length === 2 &&
            stack[0].type === "{" && stack[0].key === "chats" &&
            stack[1].type === "{" && stack[1].key === "list"
          ) {
            isFullExport = true;
          }
          stack.push({ type: "[", state: "val", key: null });
          continue;
        }

        if (ch === "}" || ch === "]") {
          await finalizeChatIfClosing();
          stack.pop();
          markValueConsumed();
          continue;
        }

        const scalarTarget = shouldCaptureScalarHere();
        if (scalarTarget) {
          captureKind = "scalar";
          captureTargetObj = scalarTarget.obj;
          captureTargetField = scalarTarget.field;
          captureBuf = ch;
        }
      }
    }

    for await (const rawChunk of chunkIteratorFromSource(source)) {
      const chunkBytes = rawChunk instanceof Uint8Array ? rawChunk : new Uint8Array(rawChunk);
      bytesProcessed += chunkBytes.byteLength;
      await processTextChunk(decoder.decode(chunkBytes, { stream: true }));

      const now = Date.now();
      if (cbs.onProgress && now - lastProgressAt >= 120) {
        lastProgressAt = now;
        cbs.onProgress({
          bytesProcessed,
          totalBytes,
          percent: totalBytes > 0 ? Math.min(99, Math.round((bytesProcessed / totalBytes) * 100)) : 0,
          chatsScanned,
          messagesScanned,
        });
      }
    }
    await processTextChunk(decoder.decode());

    if (!isFullExport && !hasTopMessages) {
      throw new Error(
        "Не найдены разделы chats или messages. Убедись, что выбран файл result.json из Telegram Desktop (формат JSON)."
      );
    }

    if (!isFullExport) {
      chatsScanned = 1;
      if (singleMessages.length > 0 && cbs.onChat) {
        await cbs.onChat(
          {
            id: singleMeta.id !== null ? singleMeta.id : 1,
            name: singleMeta.name || "Чат",
            type: singleMeta.type || "personal_chat",
          },
          singleMessages,
          true
        );
      }
    }

    if (cbs.onProgress) {
      cbs.onProgress({
        bytesProcessed,
        totalBytes: totalBytes || bytesProcessed,
        percent: 100,
        chatsScanned,
        messagesScanned,
      });
    }

    return {
      isFullExport,
      personalInfo,
      singleMeta,
      bytesProcessed,
      chatsScanned,
      messagesScanned,
    };
  }

  return {
    crc32,
    buildZipArchive,
    fileToChunkIterable,
    filterTelegramExportStream,
    streamTelegramExportChats,
    processExportFile,
  };
});
