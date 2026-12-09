import { expect, Locator } from '@playwright/test';

/** Waits until the image has been decoded with a real size; lazy images are scrolled into view first. */
export async function loaded(image: Locator) {
  await image.scrollIntoViewIfNeeded();
  await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.complete && element.naturalWidth > 0)).toBe(true);
}
