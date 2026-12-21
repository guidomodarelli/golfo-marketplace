/** Immediate human-readable output with the same fixed header as an interactive session. */
import { createPinnedHeader, launcherConfigFile } from './pinned-header.mjs';
import { isAgentSession } from './terminal-env.mjs';
import { AppTitle, createTerminalUI, Paragraph, Stack } from './terminal-ui.mjs';

/**
 * Prints a short help page or report and leaves a static copy in the scrollback.
 * @param {object} component - Declarative content without its title.
 * @param {object} options - Header identity, stream and optional report renderer.
 * @returns {void}
 */
export function printPage(component, { name, version, description, stream = process.stdout,
  ui = createTerminalUI(), agent = isAgentSession(name), ...options }) {
  const width = Math.min(80, stream.columns || 80);
  const header = !agent && stream.isTTY
    ? createPinnedHeader({ name, version, description, stream,
      configFile: launcherConfigFile(name, { overrideDirectory: process.env.VIVID_LAUNCHER_CONFIG_DIR }), ...options }) : null;
  try {
    if (header?.pin()) {
      header.print(ui.text(component, width) + '\n');
    } else {
      const title = agent ? null : AppTitle(name, version);
      stream.write(ui.text(Stack([title, Paragraph(description), component]), width) + '\n');
    }
  } finally {
    header?.unpin();
  }
}
