import { describe, expect, it } from "vitest";
import { takeFrames } from "@/lib/sse";

describe("server-sent event framing", () => {
  it("parses frames separated by CRLF", () => {
    // The regression: sse-starlette emits \r\n, and a parser that splits on \n\n
    // finds no frame boundary, drops every event, and shows an empty answer with
    // no error anywhere. Found in a browser, not in a unit test — hence this one.
    const buffer =
      'event: routed\r\ndata: {"agent":"hr"}\r\n\r\nevent: token\r\ndata: {"text":"hello "}\r\n\r\n';

    const { frames, rest } = takeFrames(buffer);

    expect(frames).toHaveLength(2);
    expect(frames[0]).toEqual({ event: "routed", data: '{"agent":"hr"}' });
    expect(frames[1]!.event).toBe("token");
    expect(rest).toBe("");
  });

  it("parses frames separated by LF", () => {
    const { frames } = takeFrames('event: done\ndata: {"reason":"complete"}\n\n');
    expect(frames).toHaveLength(1);
    expect(frames[0]!.event).toBe("done");
  });

  it("keeps a partial frame for the next chunk", () => {
    // A network chunk can end mid-frame. Treating the partial as complete produces
    // a JSON error on data that was never malformed.
    const { frames, rest } = takeFrames('event: token\r\ndata: {"text":"a"}\r\n\r\nevent: tok');

    expect(frames).toHaveLength(1);
    expect(rest).toBe("event: tok");
  });

  it("reassembles a frame split across chunks", () => {
    const first = takeFrames('event: citations\r\ndata: {"cita');
    const second = takeFrames(first.rest + 'tions":[]}\r\n\r\n');

    expect(first.frames).toHaveLength(0);
    expect(second.frames[0]).toEqual({ event: "citations", data: '{"citations":[]}' });
  });

  it("concatenates multiple data lines in one frame", () => {
    const { frames } = takeFrames("event: token\ndata: part-one\ndata: part-two\n\n");
    expect(frames[0]!.data).toBe("part-onepart-two");
  });

  it("ignores comment and heartbeat frames", () => {
    const { frames } = takeFrames(": keep-alive\r\n\r\nevent: token\r\ndata: {}\r\n\r\n");
    expect(frames).toHaveLength(1);
  });
});
