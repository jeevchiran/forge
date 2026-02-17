import * as vscode from "vscode";
import { EventForwarder } from "./eventForwarder";
import { ForgeSidebarProvider } from "./sidebarProvider";

let eventForwarder: EventForwarder;

export function activate(context: vscode.ExtensionContext): void {
  // Initialize event forwarder
  eventForwarder = new EventForwarder(context);

  // Register sidebar
  const sidebarProvider = new ForgeSidebarProvider(eventForwarder);
  context.subscriptions.push(
    vscode.window.registerTreeDataProvider(
      "forge-context-view",
      sidebarProvider
    )
  );

  // --- Event Listeners ---

  // File edit events (debounced — fires after 500ms of no typing)
  let editTimer: ReturnType<typeof setTimeout> | undefined;
  context.subscriptions.push(
    vscode.workspace.onDidChangeTextDocument((e) => {
      // Skip output channels, git, etc.
      if (e.document.uri.scheme !== "file") return;
      if (e.contentChanges.length === 0) return;

      if (editTimer) clearTimeout(editTimer);
      editTimer = setTimeout(() => {
        eventForwarder.send({
          eventType: "edit",
          filePath: e.document.uri.fsPath,
          timestamp: Date.now() / 1000,
          lineNumbers: e.contentChanges.map((c) => c.range.start.line),
        });
      }, 500);
    })
  );

  // File save events
  context.subscriptions.push(
    vscode.workspace.onDidSaveTextDocument((doc) => {
      if (doc.uri.scheme !== "file") return;

      eventForwarder.send({
        eventType: "save",
        filePath: doc.uri.fsPath,
        timestamp: Date.now() / 1000,
      });
      // Trigger dependency re-parse on save
      eventForwarder.send({
        eventType: "reparse_imports",
        filePath: doc.uri.fsPath,
        timestamp: Date.now() / 1000,
      });
    })
  );

  // Active editor change (tab switch / file focus)
  context.subscriptions.push(
    vscode.window.onDidChangeActiveTextEditor((editor) => {
      if (editor && editor.document.uri.scheme === "file") {
        eventForwarder.send({
          eventType: "view",
          filePath: editor.document.uri.fsPath,
          timestamp: Date.now() / 1000,
        });
      }
    })
  );

  // Diagnostic changes (errors / warnings)
  context.subscriptions.push(
    vscode.languages.onDidChangeDiagnostics((e) => {
      for (const uri of e.uris) {
        if (uri.scheme !== "file") continue;
        const diags = vscode.languages.getDiagnostics(uri);
        const errors = diags.filter(
          (d) => d.severity === vscode.DiagnosticSeverity.Error
        );
        if (errors.length > 0) {
          eventForwarder.send({
            eventType: "error",
            filePath: uri.fsPath,
            timestamp: Date.now() / 1000,
            metadata: { errorCount: errors.length },
          });
        }
      }
    })
  );

  // Command: Paste stack trace from clipboard
  context.subscriptions.push(
    vscode.commands.registerCommand("forge.pasteStacktrace", async () => {
      const text = await vscode.env.clipboard.readText();
      if (text) {
        eventForwarder.send({
          eventType: "stacktrace_paste",
          filePath: "",
          timestamp: Date.now() / 1000,
          metadata: { text },
        });
        vscode.window.showInformationMessage(
          "Forge: Stack trace analyzed. Context updated."
        );
      } else {
        vscode.window.showWarningMessage(
          "Forge: Clipboard is empty."
        );
      }
    })
  );

  // Command: Analyze log file
  context.subscriptions.push(
    vscode.commands.registerCommand("forge.analyzeLogFile", async () => {
      const uris = await vscode.window.showOpenDialog({
        canSelectFiles: true,
        canSelectMany: false,
        filters: { "Log files": ["log", "txt", "json"] },
        title: "Select a log file to analyze",
      });
      if (uris && uris[0]) {
        eventForwarder.send({
          eventType: "log_file_analyze",
          filePath: uris[0].fsPath,
          timestamp: Date.now() / 1000,
        });
        vscode.window.showInformationMessage(
          "Forge: Log file analyzed. Context updated."
        );
      }
    })
  );

  // Command: Manual refresh
  context.subscriptions.push(
    vscode.commands.registerCommand("forge.refreshSidebar", () => {
      sidebarProvider.refresh();
    })
  );
}

export function deactivate(): void {
  eventForwarder?.dispose();
}
