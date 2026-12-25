// Local estimates for browser or Node.js. No network calls.
const PLAIN_DECIMAL = /^(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i;

export function rank(routes, input, output) {
  if (![input, output].every(n => Number.isSafeInteger(n) && n >= 0)) throw new RangeError("Invalid tokens");
  return routes.map(route => {
    const rates = [route.input_usd_m, route.output_usd_m].map(raw => {
      if (typeof raw !== "string" && typeof raw !== "number") throw new RangeError("Invalid rate");
      const text = String(raw).trim();
      const value = Number(text);
      if (!PLAIN_DECIMAL.test(text) || !Number.isFinite(value) || value < 0) throw new RangeError("Invalid rate");
      return value;
    });
    return { ...route, usd: (rates[0] * input + rates[1] * output) / 1e6 };
  }).sort((a, b) => a.usd - b.usd);
}
