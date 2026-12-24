/** Rough centre of each grid, used to lay the brain out as a map of the United States. */
export const PLACE: Record<string, { lon: number; lat: number }> = {
  AECI: { lon: -92.5, lat: 38.3 },
  AVA: { lon: -117.4, lat: 47.7 },
  AZPS: { lon: -112.1, lat: 34.2 },
  BANC: { lon: -121.5, lat: 38.6 },
  BPAT: { lon: -120.5, lat: 46.2 },
  CISO: { lon: -119.8, lat: 36.8 },
  CPLE: { lon: -78.6, lat: 35.6 },
  DUK: { lon: -81.0, lat: 35.4 },
  EPE: { lon: -106.4, lat: 31.8 },
  ERCO: { lon: -98.0, lat: 31.0 },
  FMPP: { lon: -81.4, lat: 28.5 },
  FPL: { lon: -80.3, lat: 26.5 },
  IPCO: { lon: -115.0, lat: 43.6 },
  ISNE: { lon: -71.8, lat: 43.0 },
  JEA: { lon: -81.7, lat: 30.3 },
  LDWP: { lon: -118.3, lat: 34.1 },
  LGEE: { lon: -85.3, lat: 37.9 },
  MISO: { lon: -90.5, lat: 42.5 },
  NEVP: { lon: -115.8, lat: 37.8 },
  NWMT: { lon: -110.5, lat: 46.6 },
  NYIS: { lon: -75.0, lat: 42.8 },
  PACE: { lon: -111.0, lat: 41.2 },
  PACW: { lon: -122.6, lat: 43.5 },
  PGE: { lon: -122.7, lat: 45.3 },
  PJM: { lon: -78.5, lat: 40.2 },
  PNM: { lon: -106.6, lat: 35.1 },
  PSCO: { lon: -105.0, lat: 39.6 },
  SC: { lon: -79.8, lat: 33.4 },
  SCEG: { lon: -81.0, lat: 33.9 },
  SCL: { lon: -122.3, lat: 47.6 },
  SOCO: { lon: -85.5, lat: 32.8 },
  SRP: { lon: -111.8, lat: 33.4 },
  SWPP: { lon: -98.0, lat: 38.5 },
  TEC: { lon: -82.4, lat: 27.9 },
  TEPC: { lon: -110.9, lat: 32.1 },
  TVA: { lon: -87.0, lat: 35.6 },
};

/** Each grid's rank from west (0) to east. */
export function eastward(ids: string[]): number[] {
  const order = [...ids].sort((a, b) => (PLACE[a]?.lon ?? 0) - (PLACE[b]?.lon ?? 0));
  return ids.map((id) => order.indexOf(id));
}
