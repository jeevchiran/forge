import * as vscode from "vscode";
import { EventForwarder } from "./eventForwarder";

interface FileInfo {
  relative_path: string;
  score: number;
  level: string;
  tokens: number;
  pinned: boolean;
}

interface StatusResponse {
  hot_count: number;
  warm_count: number;
  cold_count: number;
  total_tracked: number;
  total_tokens: number;
  files: FileInfo[];
}

class ForgeTreeItem extends vscode.TreeItem {
  constructor(
    label: string,
    public detail: string,
    collapsibleState?: vscode.TreeItemCollapsibleState,
    public category?: string
  ) {
    super(label, collapsibleState ?? vscode.TreeItemCollapsibleState.None);
    this.description = detail;
    if (category) {
      this.contextValue = category;
      if (category === "hot") {
        this.iconPath = new vscode.ThemeIcon("flame");
      } else if (category === "warm") {
        this.iconPath = new vscode.ThemeIcon("circle-filled");
      } else if (category === "cold") {
        this.iconPath = new vscode.ThemeIcon("circle-outline");
      }
    }
  }
}

export class ForgeSidebarProvider
  implements vscode.TreeDataProvider<ForgeTreeItem>
{
  private _onDidChangeTreeData = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this._onDidChangeTreeData.event;
  private refreshTimer: ReturnType<typeof setInterval> | undefined;

  constructor(private eventForwarder: EventForwarder) {
    // Auto-refresh every 5 seconds
    this.refreshTimer = setInterval(() => {
      this._onDidChangeTreeData.fire();
    }, 5000);
  }

  refresh(): void {
    this._onDidChangeTreeData.fire();
  }

  async getChildren(element?: ForgeTreeItem): Promise<ForgeTreeItem[]> {
    const status = (await this.eventForwarder.getStatus()) as StatusResponse | null;
    if (!status) {
      return [
        new ForgeTreeItem("Forge backend not connected", "Waiting for MCP server..."),
      ];
    }

    if (!element) {
      // Root level: show categories
      const items: ForgeTreeItem[] = [];

      if (status.hot_count > 0) {
        items.push(
          new ForgeTreeItem(
            `Hot (${status.hot_count})`,
            "",
            vscode.TreeItemCollapsibleState.Expanded,
            "hot"
          )
        );
      }
      if (status.warm_count > 0) {
        items.push(
          new ForgeTreeItem(
            `Warm (${status.warm_count})`,
            "",
            vscode.TreeItemCollapsibleState.Collapsed,
            "warm"
          )
        );
      }
      if (status.cold_count > 0) {
        items.push(
          new ForgeTreeItem(
            `Cold (${status.cold_count})`,
            "",
            vscode.TreeItemCollapsibleState.Collapsed,
            "cold"
          )
        );
      }

      items.push(
        new ForgeTreeItem(
          `${status.total_tracked} files tracked`,
          `${status.total_tokens.toLocaleString()} tokens est.`
        )
      );

      return items;
    }

    // Child level: show files in category
    const files = (status.files || []).filter(
      (f: FileInfo) => f.level === element.category
    );

    return files.map((f: FileInfo) => {
      const item = new ForgeTreeItem(
        f.relative_path,
        `${f.score.toFixed(1)} | ${f.tokens.toLocaleString()} tok${f.pinned ? " (pinned)" : ""}`
      );
      // Make file clickable to open
      item.command = {
        command: "vscode.open",
        title: "Open File",
        arguments: [vscode.Uri.file(f.relative_path)],
      };
      return item;
    });
  }

  getTreeItem(element: ForgeTreeItem): vscode.TreeItem {
    return element;
  }

  dispose(): void {
    if (this.refreshTimer) {
      clearInterval(this.refreshTimer);
    }
    this._onDidChangeTreeData.dispose();
  }
}
