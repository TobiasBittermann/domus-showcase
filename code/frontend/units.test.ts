import { describe, expect, it } from 'vitest'

import {
  formatAmount,
  formatQuantity,
  parseQuantity,
  parseShoppingLine,
  quantityToInput,
  unitLabel,
} from '../../lib/units'

describe('parseQuantity', () => {
  it('accepts whole numbers, decimals and fractions', () => {
    expect(parseQuantity('250')).toBe(250)
    expect(parseQuantity(' 1,5 ')).toBe(1.5)
    expect(parseQuantity('0.25')).toBe(0.25)
    expect(parseQuantity('1/2')).toBe(0.5)
    expect(parseQuantity('1 1/2')).toBe(1.5)
  })

  it('treats an empty input as no quantity', () => {
    expect(parseQuantity('')).toBeNull()
    expect(parseQuantity('   ')).toBeNull()
  })

  it('rejects invalid input', () => {
    expect(parseQuantity('abc')).toBeUndefined()
    expect(parseQuantity('0')).toBeUndefined()
    expect(parseQuantity('1/0')).toBeUndefined()
    expect(parseQuantity('-2')).toBeUndefined()
    expect(parseQuantity('1,5,5')).toBeUndefined()
  })
})

describe('formatting', () => {
  it('formats quantities the German way', () => {
    expect(formatQuantity(1.5)).toBe('1,5')
    expect(formatQuantity(1 / 3)).toBe('0,33')
    expect(quantityToInput(1500.125)).toBe('1500,125')
    expect(quantityToInput(null)).toBe('')
  })

  it('combines quantity and unit', () => {
    expect(formatAmount(250, 'g')).toBe('250 g')
    expect(formatAmount(2, 'tbsp')).toBe('2 EL')
    expect(formatAmount(null, 'pinch')).toBe('Prise')
    expect(formatAmount(3, null)).toBe('3')
    expect(formatAmount(null, null)).toBe('')
    expect(unitLabel('piece')).toBe('Stk.')
  })
})

describe('parseShoppingLine', () => {
  it.each([
    ['2 l Milch', 'Milch', 2, 'l'],
    ['500g Mehl', 'Mehl', 500, 'g'],
    ['1,5 kg Kartoffeln', 'Kartoffeln', 1.5, 'kg'],
    ['6 Eier', 'Eier', 6, null],
    ['2 Zitronen', 'Zitronen', 2, null],
    ['3x Joghurt', 'Joghurt', 3, 'piece'],
    ['1 Pck. Hefe', 'Hefe', 1, 'pack'],
    ['2 Dosen Tomaten', 'Tomaten', 2, 'can'],
    ['Milch 2 l', 'Milch', 2, 'l'],
    ['Mehl 500g', 'Mehl', 500, 'g'],
    ['1/2 Bund Petersilie', 'Petersilie', 0.5, 'bunch'],
    ['  Spülmittel  ', 'Spülmittel', null, null],
    ['Vitamin C', 'Vitamin C', null, null],
  ])('reads %j', (input, name, quantity, unit) => {
    expect(parseShoppingLine(input)).toEqual({ name, quantity, unit })
  })
})
