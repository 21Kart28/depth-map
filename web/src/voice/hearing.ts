import type { Cutter } from "./cutter";
import { DownloadError } from "./files";

/** What the page asks of the worker. Each recording has a number. */
export type Ask =
  | { do: "start"; talk: number }
  | { do: "hear"; frame: Float32Array }
  | { do: "stop"; talk: number }
  | { do: "cancel" };

/** What the worker tells the page. */
export type Tell =
  | { loaded: number | null }
  | { text: string; talk: number }
  | { done: number }
  | { failed: "download" | "memory" | "other"; reason: string };

export type Ears = { cutter: Cutter; read(speech: Float32Array<ArrayBuffer>): Promise<string> };

/**
 * Does what the page asks in the order it came. What is asked before the model is there waits for
 * it, and after a download that failed it waits for the next start.
 */
export class Hearing {
  private asked: Ask[] = [];
  private ears: Ears | null = null;
  private busy = false;
  private talk = 0;
  // goes up with each cancel, so that a piece being read at that moment is not told
  private cancels = 0;

  constructor(
    private load: () => Promise<Ears>,
    private tell: (what: Tell) => void,
  ) {}

  ask(what: Ask) {
    if (what.do === "cancel") {
      this.cancels++;
      this.asked = [];
      this.ears?.cutter.clear();
      return;
    }
    this.asked.push(what);
    if (what.do === "start" || this.ears) this.work();
  }

  private async work() {
    if (this.busy) return;
    this.busy = true;
    try {
      this.ears ??= await this.load();
      for (let next = this.asked.shift(); next; next = this.asked.shift()) await this.handle(next, this.ears);
    } catch (failure) {
      this.tell({ failed: kindOf(failure), reason: String(failure) });
    } finally {
      this.busy = false;
    }
  }

  private async handle(what: Ask, { cutter, read }: Ears) {
    const { cancels } = this;
    const piece = what.do === "hear" ? await cutter.push(what.frame) : cutter.flush();
    if (piece) {
      const text = await read(piece);
      if (text && cancels === this.cancels) this.tell({ text, talk: this.talk });
    }
    if (what.do === "start") this.talk = what.talk;
    if (what.do === "stop" && cancels === this.cancels) this.tell({ done: what.talk });
  }
}

function kindOf(failure: unknown): "download" | "memory" | "other" {
  if (failure instanceof DownloadError) return "download";
  // the words differ from browser to browser
  if (failure instanceof RangeError || /memory|alloc/i.test(String(failure))) return "memory";
  return "other";
}
