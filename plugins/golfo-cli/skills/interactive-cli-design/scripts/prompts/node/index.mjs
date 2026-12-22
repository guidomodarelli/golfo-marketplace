/**
 * Prompts interactivos para CLIs en Node 18+, sin dependencias. Copiar la carpeta `node/` al proyecto (o
 * importarla) y usar `createPromptSession`; el resto se exporta para tests y para armar widgets propios.
 *
 * @module cli-prompts
 */
export { createPromptSession, showHelp, PromptUnavailableError, DEFAULT_MESSAGES, EXIT_INTERRUPTED, EXIT_TERMINATED } from './prompts.mjs';
export { KEY_SEQUENCES, controlSequence, describeKey, splitKeys } from './keys.mjs';
export { choicesShowIcons, displayLabel, optionGroups, optionSubgroups, visibleWindow, windowSize, MAXIMUM_VISIBLE_OPTIONS, MINIMUM_GROUPED_OPTIONS, MINIMUM_VISIBLE_OPTIONS } from './matching.mjs';
export { editDistance, filterChoices, filterMatch, rankChoices, suggestionMatch } from './filtering.mjs';
export { LEGEND_PAIRS, LEGEND_SEPARATOR, legendPairs, layoutLegend, shortcutColumns } from './legend.mjs';
export { DEFAULT_THEME, createPainter, detectColorDepth, isAgentSession, agentOverrideVariable, promptAvailability } from './style.mjs';
export { stripAnsi, normalizeForMatch, visibleWidth, truncateToWidth } from './text.mjs';
export { TimeField, TimePicker, TimePrompt, TimeSelection, parseTime, timeInput, timeLabel, timePattern } from './terminal-time.mjs';
export { createKeyboard } from './keyboard.mjs';
export { choice, defineCli, DefinitionError, describeCli, many, number, path, secret, text, time, toggle, waitNote } from './definition.mjs';
export { cliHelp } from './definition-help.mjs';
export { askParameter } from './parameter-prompts.mjs';
export { CliError, runCli } from './run-cli.mjs';
export { CommandBuilder } from './command-builder.mjs';
export { openHelp } from './interactive-help.mjs';
export { copyText } from './clipboard.mjs';
export { commandParts, missingError, parseCommandLine, quoteArgument, splitCommand, UsageError, usageDocument } from './command-line.mjs';
