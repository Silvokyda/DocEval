const fold = (text: string) => text.normalize("NFKC").toLowerCase();

/**
 * Finds which text fragments of a PDF page contain a passage.
 *
 * PDF text arrives as many small fragments whose spacing differs from the extracted text, so
 * whitespace is ignored on both sides. Returns [] when the passage is not on the page.
 */
export function matchingFragments(fragments: string[], passage: string): number[] {
  const needle = fold(passage).replace(/\s+/g, "");
  if (!needle) return [];
  let text = "";
  const owner: number[] = [];
  fragments.forEach((fragment, i) => {
    const clean = fold(fragment).replace(/\s+/g, "");
    text += clean;
    for (let c = 0; c < clean.length; c++) owner.push(i);
  });
  const start = text.indexOf(needle);
  return start < 0 ? [] : [...new Set(owner.slice(start, start + needle.length))];
}
