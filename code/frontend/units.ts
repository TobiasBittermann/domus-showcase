import type { components } from '../api/schema'

export type Unit = components['schemas']['Unit']

/** Units in the order they are offered, with their German labels. */
export const UNITS: { value: Unit; label: string }[] = [
  { value: 'g', label: 'g' },
  { value: 'kg', label: 'kg' },
  { value: 'ml', label: 'ml' },
  { value: 'l', label: 'l' },
  { value: 'piece', label: 'Stk.' },
  { value: 'tbsp', label: 'EL' },
  { value: 'tsp', label: 'TL' },
  { value: 'pinch', label: 'Prise' },
  { value: 'bunch', label: 'Bund' },
  { value: 'can', label: 'Dose' },
  { value: 'pack', label: 'Pck.' },
  { value: 'clove', label: 'Zehe' },
  { value: 'slice', label: 'Scheibe' },
  { value: 'bottle', label: 'Flasche' },
]

const LABELS = Object.fromEntries(UNITS.map((u) => [u.value, u.label])) as Record<Unit, string>

export function unitLabel(unit: Unit | null | undefined): string {
  return unit ? LABELS[unit] : ''
}

/**
 * Parses a quantity typed by the user: "250", "1,5", "1.5", "1/2" or "1 1/2".
 * An empty input means "no quantity" (null); invalid input gives undefined.
 */
export function parseQuantity(input: string): number | null | undefined {
  const text = input.trim()
  if (!text) return null
  const mixed = /^(?:(\d+)\s+)?(\d+)\s*\/\s*(\d+)$/.exec(text)
  let value: number
  if (mixed) {
    const [, whole, num, den] = mixed
    if (Number(den) === 0) return undefined
    value = Number(whole ?? 0) + Number(num) / Number(den)
  } else if (/^\d+(?:[.,]\d+)?$/.test(text)) {
    value = Number(text.replace(',', '.'))
  } else {
    return undefined
  }
  return value > 0 && value < 10_000_000 ? value : undefined
}

const displayFormat = new Intl.NumberFormat('de-DE', { maximumFractionDigits: 2 })
const inputFormat = new Intl.NumberFormat('de-DE', {
  maximumFractionDigits: 3,
  useGrouping: false,
})

/** Quantity for display, e.g. 1.5 → "1,5". */
export function formatQuantity(value: number): string {
  return displayFormat.format(value)
}

/** Quantity as the text of an input field (no thousands separator). */
export function quantityToInput(value: number | null | undefined): string {
  return value == null ? '' : inputFormat.format(value)
}

/** "250 g", "2 EL", "1 Stk." – or an empty string without a quantity. */
export function formatAmount(
  quantity: number | null | undefined,
  unit: Unit | null | undefined,
): string {
  return [quantity != null ? formatQuantity(quantity) : '', unitLabel(unit)]
    .filter(Boolean)
    .join(' ')
}

// Ways to write a unit in the quick entry of the shopping list
const UNIT_WORDS: Record<string, Unit> = {
  g: 'g',
  gr: 'g',
  gramm: 'g',
  kg: 'kg',
  kilo: 'kg',
  ml: 'ml',
  l: 'l',
  liter: 'l',
  stk: 'piece',
  'stk.': 'piece',
  stück: 'piece',
  x: 'piece',
  el: 'tbsp',
  tl: 'tsp',
  prise: 'pinch',
  prisen: 'pinch',
  bund: 'bunch',
  dose: 'can',
  dosen: 'can',
  pck: 'pack',
  'pck.': 'pack',
  pkg: 'pack',
  packung: 'pack',
  packungen: 'pack',
  zehe: 'clove',
  zehen: 'clove',
  scheibe: 'slice',
  scheiben: 'slice',
  flasche: 'bottle',
  flaschen: 'bottle',
  fl: 'bottle',
  'fl.': 'bottle',
}

export type ShoppingLine = { name: string; quantity: number | null; unit: Unit | null }

/**
 * Reads a quick entry like "2 l Milch", "500g Mehl", "1,5 kg Kartoffeln",
 * "3x Joghurt", "Milch 2 l" or just "Spülmittel".
 */
export function parseShoppingLine(input: string): ShoppingLine {
  const text = input.trim().replace(/\s+/g, ' ')
  // Mixed fractions and fractions before plain numbers, so "1/2" is not read as "1"
  const amount = String.raw`(\d+ \d+\/\d+|\d+\s*\/\s*\d+|\d+(?:[.,]\d+)?)`
  const word = String.raw`([\p{L}]+\.?)`

  // Amount first: "2 l Milch", "500g Mehl", "6 Eier", "2 rote Paprika"
  const first = new RegExp(String.raw`^${amount}\s*(?:${word}\s+)?(.+)$`, 'u').exec(text)
  if (first) {
    const quantity = parseQuantity(first[1])
    if (quantity) {
      const [, , unitWord, rest] = first
      if (!unitWord) return { name: rest, quantity, unit: null }
      const unit = UNIT_WORDS[unitWord.toLowerCase()]
      // An unknown word belongs to the name
      return unit
        ? { name: rest, quantity, unit }
        : { name: `${unitWord} ${rest}`, quantity, unit: null }
    }
  }

  // Amount last: "Milch 2 l", "Mehl 500g"
  const last = new RegExp(String.raw`^(.+?)\s+${amount}\s*${word}?$`, 'u').exec(text)
  if (last) {
    const quantity = parseQuantity(last[2])
    const unit = last[3] ? UNIT_WORDS[last[3].toLowerCase()] : null
    if (quantity && unit !== undefined) return { name: last[1], quantity, unit }
  }
  return { name: text, quantity: null, unit: null }
}
