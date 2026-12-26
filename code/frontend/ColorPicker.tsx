import { useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'

import { hexToHsv, hexToRgb, hsvToHex, hsvToRgb, type Hsv } from '../../lib/color'
import { MEMBER_COLORS } from '../../lib/memberColors'

const clamp01 = (n: number) => Math.min(1, Math.max(0, n))

/**
 * Free color choice: a saturation/brightness area, a hue slider, hex and RGB
 * fields and a few quick colors. Works with mouse, touch and keyboard.
 */
export function ColorPicker({
  value,
  onChange,
  label,
}: {
  value: string
  onChange: (hex: string) => void
  label: string
}) {
  // Kept as HSV so the hue survives dragging into black or white
  const [hsv, setHsv] = useState<Hsv>(() => hexToHsv(value) ?? { h: 210, s: 0.8, v: 0.84 })
  const [hexText, setHexText] = useState(value)
  const area = useRef<HTMLDivElement>(null)
  const hex = hsvToHex(hsv)
  const rgb = hsvToRgb(hsv)

  function update(next: Hsv) {
    setHsv(next)
    const nextHex = hsvToHex(next)
    setHexText(nextHex)
    onChange(nextHex)
  }

  function setFromHex(text: string) {
    setHexText(text)
    const next = hexToHsv(text.startsWith('#') ? text : `#${text}`)
    if (next) {
      // Grey has no hue of its own: keep the current one
      setHsv(next.s === 0 ? { ...next, h: hsv.h } : next)
      onChange(hsvToHex(next))
    }
  }

  function setFromRgb(channel: 'r' | 'g' | 'b', raw: string) {
    const n = Math.min(255, Math.max(0, Number(raw) || 0))
    const current = hexToRgb(hex)!
    setFromHex(
      `#${[current.r, current.g, current.b]
        .map((c, i) => (['r', 'g', 'b'][i] === channel ? n : c).toString(16).padStart(2, '0'))
        .join('')}`,
    )
  }

  function pick(e: PointerEvent<HTMLDivElement>) {
    const box = area.current!.getBoundingClientRect()
    update({
      h: hsv.h,
      s: clamp01((e.clientX - box.left) / box.width),
      v: clamp01(1 - (e.clientY - box.top) / box.height),
    })
  }

  function handleAreaKey(e: KeyboardEvent) {
    const step = e.shiftKey ? 0.1 : 0.02
    const moves: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0],
      ArrowRight: [step, 0],
      ArrowUp: [0, step],
      ArrowDown: [0, -step],
    }
    const move = moves[e.key]
    if (!move) return
    e.preventDefault()
    update({ h: hsv.h, s: clamp01(hsv.s + move[0]), v: clamp01(hsv.v + move[1]) })
  }

  return (
    <div className="color-panel" role="group" aria-label={label}>
      <div
        ref={area}
        className="color-area"
        style={{ background: `hsl(${hsv.h} 100% 50%)` }}
        role="slider"
        tabIndex={0}
        aria-label="Sättigung und Helligkeit"
        aria-valuetext={hex}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId)
          pick(e)
        }}
        onPointerMove={(e) => e.buttons === 1 && pick(e)}
        onKeyDown={handleAreaKey}
      >
        <span
          className="color-area-thumb"
          style={{ left: `${hsv.s * 100}%`, top: `${(1 - hsv.v) * 100}%`, background: hex }}
        />
      </div>
      <input
        type="range"
        className="hue-slider"
        aria-label="Farbton"
        min={0}
        max={359}
        value={Math.round(hsv.h)}
        onChange={(e) => update({ ...hsv, h: Number(e.target.value) })}
      />
      <div className="color-fields">
        <span className="color-preview" style={{ background: hex }} aria-hidden="true" />
        <label className="field">
          <span className="label">HEX</span>
          <input
            className="input"
            value={hexText}
            maxLength={7}
            spellCheck={false}
            aria-invalid={!hexToRgb(hexText)}
            onChange={(e) => setFromHex(e.target.value)}
            onBlur={() => setHexText(hex)}
          />
        </label>
        {(['r', 'g', 'b'] as const).map((c) => (
          <label key={c} className="field">
            <span className="label">{c.toUpperCase()}</span>
            <input
              className="input"
              type="number"
              min={0}
              max={255}
              value={Math.round(rgb[c])}
              onChange={(e) => setFromRgb(c, e.target.value)}
            />
          </label>
        ))}
      </div>
      <div className="color-quick" role="group" aria-label="Schnellwahl">
        {MEMBER_COLORS.map((c) => (
          <button
            key={c}
            type="button"
            className="color-swatch"
            style={{ background: c }}
            aria-label={c}
            aria-pressed={hex === c}
            onClick={() => setFromHex(c)}
          />
        ))}
      </div>
    </div>
  )
}
