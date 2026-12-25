const fold = (text: string) => text.normalize("NFKC").toLowerCase();

const TABLE_ROW = "Table row: ";

/** The parts of a passage that are printed together on the page. */
function printedParts(passage: string): string[] {
  const parts = [""];
  for (const line of passage.split("\n")) {
    if (line.startsWith(TABLE_ROW)) {
      // Extraction adds "Heading: " before each value of a table row; the page shows only the values.
      const values = line.slice(TABLE_ROW.length).split("; ").map((cell) => cell.slice(cell.indexOf(": ") + 2));
      parts.push(values.join(""), "");
    } else {
      parts[parts.length - 1] += `${line}\n`;
    }
  }
  return parts.map((part) => fold(part).replace(/\s+/g, "")).filter(Boolean);
}

/**
 * Finds which text fragments of a PDF page contain a passage.
 *
 * PDF text arrives as many small fragments whose spacing differs from the extracted text, so
 * whitespace is ignored on both sides. Returns [] when the passage is not on the page.
 */
export function matchingFragments(fragments: string[], passage: string): number[] {
  let text = "";
  const owner: number[] = [];
  fragments.forEach((fragment, i) => {
    const clean = fold(fragment).replace(/\s+/g, "");
    text += clean;
    for (let c = 0; c < clean.length; c++) owner.push(i);
  });
  const found = new Set<number>();
  for (const part of printedParts(passage)) {
    const start = text.indexOf(part);
    if (start >= 0) owner.slice(start, start + part.length).forEach((i) => found.add(i));
  }
  return [...found];
}
