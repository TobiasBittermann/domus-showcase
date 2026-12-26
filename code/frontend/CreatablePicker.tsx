import { useId, useRef, useState, type KeyboardEvent, type Ref } from 'react'

const MAX_OPTIONS = 8

type Named = { id: string; name: string }

/**
 * Search field with suggestions (ARIA combobox). Suggestions are picked with the
 * arrow keys or a click. Otherwise the typed name counts once the field is left
 * or Enter is pressed: the entry of that name, or – if there is none – a new one
 * created right away, without asking.
 */
export function CreatablePicker<T extends Named>({
  items,
  selected,
  onSelect,
  create,
  creating = false,
  error = null,
  onTyping,
  label,
  showLabel = false,
  placeholder,
  inputRef,
  autoFocus = false,
  maxLength = 100,
}: {
  items: T[]
  selected: T | null
  onSelect: (item: T | null) => void
  /** Creates an entry for an unknown name; calls `done` with it when it is stored */
  create: (name: string, done: (item: T) => void) => void
  creating?: boolean
  /** Message when creating failed */
  error?: string | null
  /** Called on every keystroke, e.g. to reset an error */
  onTyping?: () => void
  label: string
  /** Visible label above the field instead of one for screen readers only */
  showLabel?: boolean
  placeholder?: string
  inputRef?: Ref<HTMLInputElement>
  autoFocus?: boolean
  maxLength?: number
}) {
  const id = useId()
  const [text, setText] = useState(selected?.name ?? '')
  const [open, setOpen] = useState(false)
  // Highlighted suggestion; none until chosen with the arrow keys
  const [active, setActive] = useState(-1)
  // The entry just taken; blur fires right after picking (focus moves on)
  // and must not take the text a second time
  const taken = useRef<T | null>(selected)

  const query = text.trim().toLowerCase()
  const matches = items
    .filter((i) => i.name.toLowerCase().includes(query))
    // Names starting with the query first
    .sort(
      (a, b) =>
        Number(!a.name.toLowerCase().startsWith(query)) -
        Number(!b.name.toLowerCase().startsWith(query)),
    )
    .slice(0, MAX_OPTIONS)
  const exact = items.find((i) => i.name.toLowerCase() === query)
  const showList = open && matches.length > 0 && selected === null

  function pick(item: T) {
    taken.current = item
    setText(item.name)
    setOpen(false)
    onSelect(item)
  }

  /** Take the typed name: the entry of that name, or a new one. */
  function accept() {
    if (taken.current || !query || creating) return
    if (exact) return pick(exact)
    create(text.trim(), pick)
  }

  function handleKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      if (!showList) {
        setOpen(true)
        return
      }
      const step = e.key === 'ArrowDown' ? 1 : -1
      setActive((i) => (i + step + matches.length) % matches.length)
    } else if (e.key === 'Enter') {
      if (selected) return
      e.preventDefault()
      if (showList && matches[active]) pick(matches[active])
      else accept()
    } else if (e.key === 'Escape' && showList) {
      // Close only the list, not a surrounding dialog
      e.preventDefault()
      e.stopPropagation()
      setOpen(false)
    }
  }

  return (
    <div className="combobox">
      <label className={showLabel ? 'label' : 'visually-hidden'} htmlFor={`${id}-input`}>
        {label}
      </label>
      <input
        className="input"
        id={`${id}-input`}
        ref={inputRef}
        role="combobox"
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={showList && active >= 0 ? `${id}-opt-${active}` : undefined}
        value={text}
        placeholder={placeholder}
        maxLength={maxLength}
        autoComplete="off"
        autoFocus={autoFocus}
        // In dialogs the focus is set after opening (see Modal)
        data-autofocus={autoFocus || undefined}
        onChange={(e) => {
          setText(e.target.value)
          setActive(-1)
          setOpen(true)
          taken.current = null
          onTyping?.()
          if (selected) onSelect(null)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => {
          setOpen(false)
          accept()
        }}
        onKeyDown={handleKeyDown}
      />
      {showList && (
        <ul
          id={`${id}-list`}
          role="listbox"
          className="combobox-list"
          aria-label={`${label}: Vorschläge`}
        >
          {matches.map((item, i) => (
            <li
              key={item.id}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              // Keep the focus in the input, so blur does not take the typed text first
              onMouseDown={(e) => e.preventDefault()}
              onMouseEnter={() => setActive(i)}
              onClick={() => pick(item)}
            >
              {item.name}
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="form-error">
          {error}
        </p>
      )}
    </div>
  )
}
