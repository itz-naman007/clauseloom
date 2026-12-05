import { describe, it, expect } from 'vitest';
import { readEvents, type ChatEvent } from './chat';

function streamOf(chunks: Uint8Array[]) {
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(chunk);
      controller.close();
    },
  });
}

describe('assistant stream reader', () => {
  it('rebuilds events split across chunks, including multi-byte Hindi text', async () => {
    const text =
      '{"type":"sources","sources":[]}\n{"type":"delta","text":"जमा राशि "}\n{"type":"delta","text":"(Clause 3)"}\n{"type":"done"}';
    const bytes = new TextEncoder().encode(text);
    // Cut inside a Devanagari character and inside a JSON line.
    const cuts = [7, 45, 46, 61, bytes.length];
    const chunks = cuts.map((end, i) => bytes.slice(i ? cuts[i - 1] : 0, end));
    const events: ChatEvent[] = [];
    for await (const event of readEvents(streamOf(chunks))) events.push(event);
    expect(events.map((e) => e.type)).toEqual(['sources', 'delta', 'delta', 'done']);
    expect(events.flatMap((e) => (e.type === 'delta' ? [e.text] : [])).join('')).toBe('जमा राशि (Clause 3)');
  });
});
