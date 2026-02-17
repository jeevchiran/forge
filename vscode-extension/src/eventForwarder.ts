import * as vscode from "vscode";
import * as fs from "fs";
import * as path from "path";
import * as http from "http";

interface ForgeEvent {
  eventType: string;
  filePath: string;
  timestamp: number;
  lineNumbers?: number[];
  metadata?: Record<string, unknown>;
}

export class EventForwarder {
  private port: number | null = null;
  private portWatcher: vscode.FileSystemWatcher | null = null;
  private pendingEvents: ForgeEvent[] = [];
  private workspaceRoot: string | undefined;

  constructor(context: vscode.ExtensionContext) {
    this.workspaceRoot =
      vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;

    this.discoverPort();

    if (this.workspaceRoot) {
      this.portWatcher = vscode.workspace.createFileSystemWatcher(
        new vscode.RelativePattern(this.workspaceRoot, ".forge/port")
      );
      this.portWatcher.onDidChange(() => this.discoverPort());
      this.portWatcher.onDidCreate(() => this.discoverPort());
      context.subscriptions.push(this.portWatcher);
    }
  }

  private discoverPort(): void {
    if (!this.workspaceRoot) return;

    const portFile = path.join(this.workspaceRoot, ".forge", "port");
    try {
      const content = fs.readFileSync(portFile, "utf-8").trim();
      this.port = parseInt(content, 10);
      if (isNaN(this.port)) {
        this.port = null;
        return;
      }
      // Flush pending events
      for (const event of this.pendingEvents) {
        this.sendHttp(event);
      }
      this.pendingEvents = [];
    } catch {
      this.port = null;
    }
  }

  send(event: ForgeEvent): void {
    if (this.port === null) {
      this.pendingEvents.push(event);
      if (this.pendingEvents.length > 100) {
        this.pendingEvents.shift();
      }
      return;
    }
    this.sendHttp(event);
  }

  private sendHttp(event: ForgeEvent): void {
    const data = JSON.stringify(event);
    const options: http.RequestOptions = {
      hostname: "127.0.0.1",
      port: this.port!,
      path: "/event",
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Content-Length": Buffer.byteLength(data),
      },
      timeout: 1000,
    };

    const req = http.request(options);
    req.on("error", () => {
      // Fire and forget — ignore connection errors
    });
    req.write(data);
    req.end();
  }

  async getStatus(): Promise<Record<string, unknown> | null> {
    if (this.port === null) return null;

    return new Promise((resolve) => {
      http
        .get(`http://127.0.0.1:${this.port}/status`, (res) => {
          let body = "";
          res.on("data", (chunk: string) => (body += chunk));
          res.on("end", () => {
            try {
              resolve(JSON.parse(body));
            } catch {
              resolve(null);
            }
          });
        })
        .on("error", () => resolve(null));
    });
  }

  dispose(): void {
    this.portWatcher?.dispose();
  }
}
