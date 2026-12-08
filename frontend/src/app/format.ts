const number = new Intl.NumberFormat("es-ES", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
export const temperature = (value: number | null): string =>
  value === null ? "No disponible" : `${number.format(value)} °C`;
export const shortDate = (date: string): string =>
  `${date.slice(8, 10)}/${date.slice(5, 7)}`;
