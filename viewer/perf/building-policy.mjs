// Which presentation policy a building's page uses, for the measurement tools: the "building-policy"
// entry of its import map, as in the browser. A policy file that merely exists is not evidence; the
// Bundeshaus keeps its former one for archived models.
// html: the text of reconstructions/<id>/index.html; pageURL: where it is. Returns a URL.
export function buildingPolicyURL(html, pageURL) {
  const map = html.match(/<script type="importmap">([\s\S]*?)<\/script>/)?.[1];
  const entry = map && JSON.parse(map).imports?.['building-policy'];
  if (!entry) throw new Error(`No "building-policy" in the import map of ${pageURL}`);
  return new URL(entry, pageURL).href;
}
