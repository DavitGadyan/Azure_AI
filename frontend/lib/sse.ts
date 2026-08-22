/**
 * Server-sent event framing.
 *
 * Pulled out of the client and tested on its own because of a bug that only appeared
 * in a browser: the server emits CRLF line endings, the parser split on "\n\n", and
 * so it never found a frame boundary. Every event was silently dropped and the UI just
 * showed an empty answer with no error anywhere. Normalising line endings is one line;
 * finding out that it was needed took a round trip through a real browser.
 */

export interface SseFrame {
  event: string;
  data: string;
}

/**
 * Splits a buffer into complete frames, returning the remainder.
 *
 * The remainder matters: a chunk from the network can end mid-frame, and treating a
 * partial frame as complete produces a JSON parse error on perfectly good data.
 */
export function takeFrames(buffer: string): { frames: SseFrame[]; rest: string } {
  const normalised = buffer.replace(/\r\n/g, "\n");
  const parts = normalised.split("\n\n");
  const rest = parts.pop() ?? "";

  const frames: SseFrame[] = [];
  for (const part of parts) {
    let event = "";
    let data = "";
    for (const line of part.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      // Multiple data: lines in one frame are concatenated, per the SSE spec.
      else if (line.startsWith("data:")) data += line.slice(5).trim();
    }
    if (event && data) frames.push({ event, data });
  }
  return { frames, rest };
}
