// Integer satang, never floating-point. API decimal strings remain exact.
const MAX_CENTS = 99999999999999999999n;
export function toCents(value: string): bigint | null {
  if (!/^\d{1,18}(\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ""] = value.split(".");
  const result = BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"));
  return result <= MAX_CENTS ? result : null;
}
export function fromCents(value: bigint): string {
  return `${value / 100n}.${(value % 100n).toString().padStart(2, "0")}`;
}
export function withinMoneyLimit(value: bigint): boolean {
  return value > 0n && value <= MAX_CENTS;
}
