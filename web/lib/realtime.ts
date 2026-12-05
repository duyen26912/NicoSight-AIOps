/** One same-origin socket per tab. REST remains the source of truth. */
export interface IncidentEvent {
  type: "incident.created" | "incident.updated" | "proposal.updated" | "diagnosis.step" | "ready" | "sync.required";
  incident_id?: string;
  proposal_id?: string;
  at?: string;
}

type Socket = Pick<WebSocket, "close" | "onopen" | "onmessage" | "onclose" | "onerror">;
type Timer = ReturnType<typeof setTimeout>;
type Schedule = (callback: () => void, delay: number) => Timer;
type Cancel = (timer: Timer) => void;
type Listener = (event: IncidentEvent) => void;

export class IncidentStream {
  private listeners = new Set<Listener>();
  private statusListeners = new Set<() => void>();
  /** true sau khi nhận frame hợp lệ đầu tiên (`ready`), false khi mất kết nối / dừng — để polling giãn ra khi có realtime. */
  connected = false;
  private socket: Socket | null = null;
  private retry: Timer | null = null;
  private watchdog: Timer | null = null;
  private attempts = 0;
  private url: () => string;
  private create: (url: string) => Socket;
  private schedule: Schedule;
  private cancel: Cancel;

  constructor(
    url: () => string,
    create = (url: string): Socket => new WebSocket(url),
    schedule: Schedule = (callback, delay) => setTimeout(callback, delay),
    cancel: Cancel = (timer) => clearTimeout(timer),
  ) {
    this.url = url;
    this.create = create;
    this.schedule = schedule;
    this.cancel = cancel;
  }

  subscribe(listener: Listener): () => void {
    this.listeners.add(listener);
    if (!this.socket && !this.retry) this.connect();
    return () => {
      this.listeners.delete(listener);
      if (!this.listeners.size) this.stop();
    };
  }

  /** Theo dõi `connected` (dùng với useSyncExternalStore). */
  onStatus = (listener: () => void): (() => void) => {
    this.statusListeners.add(listener);
    return () => {
      this.statusListeners.delete(listener);
    };
  };

  private setConnected(value: boolean) {
    if (this.connected === value) return;
    this.connected = value;
    for (const listener of this.statusListeners) listener();
  }

  private connect() {
    if (!this.listeners.size) return;
    let socket: Socket;
    try {
      socket = this.create(this.url());
    } catch {
      this.reconnect();
      return;
    }
    this.socket = socket;
    this.armWatchdog(socket);
    socket.onopen = () => this.armWatchdog(socket);
    socket.onmessage = ({ data }) => {
      if (this.socket !== socket) return;
      let event: IncidentEvent | { type: "heartbeat" };
      try {
        event = JSON.parse(String(data));
      } catch {
        return;
      }
      if (!event || typeof event !== "object") return;
      if (event.type === "heartbeat") {
        this.armWatchdog(socket);
        return;
      }
      if (!["ready", "sync.required", "incident.created", "incident.updated", "proposal.updated", "diagnosis.step"].includes(event.type)) return;
      if (event.type !== "ready" && event.type !== "sync.required" && typeof event.incident_id !== "string") return;
      this.attempts = 0;
      this.armWatchdog(socket);
      this.setConnected(true);
      for (const listener of this.listeners) listener(event);
    };
    socket.onclose = () => this.disconnected(socket);
    socket.onerror = () => this.disconnected(socket);
  }

  private armWatchdog(socket: Socket) {
    if (socket !== this.socket) return;
    if (this.watchdog) this.cancel(this.watchdog);
    this.watchdog = this.schedule(() => this.disconnected(socket), 45_000);
  }

  private disconnected(socket: Socket) {
    if (socket !== this.socket) return;
    this.socket = null;
    this.setConnected(false);
    socket.onclose = socket.onerror = socket.onopen = socket.onmessage = null;
    socket.close();
    if (this.watchdog) this.cancel(this.watchdog);
    this.watchdog = null;
    this.reconnect();
  }

  private reconnect() {
    if (!this.listeners.size || this.retry) return;
    const delay = Math.min(500 * 2 ** this.attempts++, 10_000);
    this.retry = this.schedule(() => {
      this.retry = null;
      this.connect();
    }, delay);
  }

  private stop() {
    if (this.retry) this.cancel(this.retry);
    if (this.watchdog) this.cancel(this.watchdog);
    this.retry = this.watchdog = null;
    this.setConnected(false);
    const socket = this.socket;
    this.socket = null;
    if (socket) {
      socket.onclose = socket.onerror = socket.onopen = socket.onmessage = null;
      socket.close();
    }
    this.attempts = 0;
  }
}

export const incidentStream = new IncidentStream(() => {
  const url = new URL("/api/v1/ws", window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
});
