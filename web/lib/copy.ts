/** "Copy for Claude": one plain-text block with everything Claude needs to discuss the idea in chat. */

export type Copyable = {
  id: number;
  kind: "direct" | "indirect";
  idea_date: string;
  headline: string;
  speaker: string | null;
  speaker_role: string | null;
  quote: string | null;
  news_fact: string;
  fact_quote: string;
  hook: string;
  most_people: string;
  shift_line: string;
  caption: string;
  owner_notes: string | null;
  url: string;
  source: string;
  sensitive: boolean;
};

export function copyForClaude(idea: Copyable): string {
  const lines = [
    `POV idea #${idea.id} (${idea.kind === "direct" ? "quote" : "POV shift"}, ${idea.idea_date})`,
    `News: ${idea.headline}`,
    `Source: ${idea.source}, ${idea.url}`,
    `Fact from the article: "${idea.fact_quote}"`,
  ];
  if (idea.quote) {
    lines.push(`Quote: "${idea.quote}", ${idea.speaker}${idea.speaker_role ? ` (${idea.speaker_role})` : ""}`);
  }
  lines.push(
    "",
    "Current draft:",
    `1. Hook: ${idea.hook}`,
    `2. Shift: Most people think ${idea.most_people} -> ${idea.shift_line}`,
    `Caption: ${idea.caption}`,
  );
  if (idea.sensitive) lines.push("", "Note: sensitive story, handle with respect.");
  lines.push("", "My notes:", idea.owner_notes?.trim() || "(none yet)", "", "Please help me with this post.");
  return lines.join("\n");
}
