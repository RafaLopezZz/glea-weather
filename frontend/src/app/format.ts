const number = new Intl.NumberFormat("es-ES", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
export const temperature = (value: number | null): string =>
  value === null ? "No disponible" : `${number.format(value)} °C`;
export const shortDate = (date: string): string =>
  `${date.slice(8, 10)}/${date.slice(5, 7)}`;
const MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const month = (date: string): string => MONTHS[Number(date.slice(5, 7)) - 1];
/** «ene 24» for an ISO date. */
export const monthLabel = (date: string): string => `${month(date)} ${date.slice(2, 4)}`;
/** ISO date of an instant in Madrid, where the daily pipeline and AEMET dates live. */
export const madridDate = (instant: string): string =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid", year: "numeric", month: "2-digit", day: "2-digit" })
    .format(new Date(instant));
/** «8-dic» for an ISO date. */
export const dayMonth = (date: string): string => `${Number(date.slice(8, 10))}-${month(date)}`;
/** «2 oct 2025» for an ISO date. */
export const longDate = (date: string): string =>
  `${Number(date.slice(8, 10))} ${month(date)} ${date.slice(0, 4)}`;
