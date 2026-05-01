/**
 * OMNI-FT Dashboard — Markdown Parsers
 * Parses MEMORY.md and session log Markdown into structured data.
 */

const MAX_STEP_MESSAGE_LENGTH = 120;

/**
 * Parse MEMORY.md content into sections with bullet-point items.
 * Deduplicates repeated entries within each section.
 *
 * @param {string} markdown - Raw MEMORY.md content
 * @returns {Object} Map of section name → string[] items
 */
function parseMemory(markdown) {
  if (!markdown) return {};

  const sections = {};
  let currentSection = null;
  const placeholders = [
    '(will be learned)',
    'Name: (will be learned)',
    '(will learn your preferences over time)',
    '(will learn which apps you use and how)',
  ];

  for (const line of markdown.split('\n')) {
    const trimmed = line.trim();

    if (trimmed.startsWith('# ')) {
      currentSection = trimmed.slice(2).trim();
      sections[currentSection] = [];
    } else if (currentSection && trimmed.startsWith('- ')) {
      const bullet = trimmed.slice(2).trim();
      if (bullet && !placeholders.some(p => bullet === p || bullet.startsWith(p))) {
        sections[currentSection].push(bullet);
      }
    }
  }

  // Deduplicate within each section (normalize trailing periods first)
  for (const key of Object.keys(sections)) {
    const normalized = sections[key].map(s => s.replace(/\.$/, ''));
    sections[key] = [...new Set(normalized)];
  }

  return sections;
}

/**
 * Parse a session log Markdown file into structured entries.
 *
 * @param {string} markdown - Raw session Markdown content
 * @returns {Array<Object>} Array of { time, command, app, actionCount, result, steps }
 */
function parseSession(markdown) {
  if (!markdown) return [];

  const entries = [];
  const blocks = markdown.split(/^## /m).filter(Boolean);

  for (const block of blocks) {
    const headerMatch = block.match(/^(\d{2}:\d{2})\s*--\s*"(.+?)"/);
    if (!headerMatch) continue;

    const time = headerMatch[1];
    const command = headerMatch[2];

    const appMatch = block.match(/- App:\s*(.+)/);
    const actionsMatch = block.match(/- Actions:\s*(\d+)/);
    const resultMatch = block.match(/- Result:\s*(Success|Failed)/);
    const actionCount = actionsMatch ? parseInt(actionsMatch[1], 10) : 0;

    // Filter out transcription noise — any single-word command is never a valid
    // voice instruction regardless of how many actions it accidentally triggered.
    if (command.trim().split(/\s+/).length <= 1) continue;

    // Parse steps, filtering out hint lines
    const steps = [];
    const stepRegex = /- \[(OK|FAIL)\]\s*(.+)/g;
    let match;
    while ((match = stepRegex.exec(block)) !== null) {
      let message = match[2].trim();

      // Truncate long messages
      if (message.length > MAX_STEP_MESSAGE_LENGTH) {
        message = message.slice(0, MAX_STEP_MESSAGE_LENGTH - 3) + '...';
      }

      steps.push({
        status: match[1],
        message: message,
      });
    }

    // Deduplicate consecutive identical steps
    const dedupedSteps = [];
    let repeatCount = 0;
    for (let i = 0; i < steps.length; i++) {
      if (i > 0 && steps[i].message === steps[i - 1].message && steps[i].status === steps[i - 1].status) {
        repeatCount++;
      } else {
        if (repeatCount > 0 && dedupedSteps.length > 0) {
          dedupedSteps[dedupedSteps.length - 1].message += ` (x${repeatCount + 1})`;
        }
        dedupedSteps.push({ ...steps[i] });
        repeatCount = 0;
      }
    }
    if (repeatCount > 0 && dedupedSteps.length > 0) {
      dedupedSteps[dedupedSteps.length - 1].message += ` (x${repeatCount + 1})`;
    }

    entries.push({
      time,
      command,
      app: appMatch ? appMatch[1].trim() : 'Unknown',
      actionCount,
      result: resultMatch ? resultMatch[1] : 'Unknown',
      steps: dedupedSteps,
    });
  }

  return entries.reverse(); // Newest first
}
