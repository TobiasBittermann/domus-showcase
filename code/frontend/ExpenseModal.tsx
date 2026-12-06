import { useRef, useState, type FormEvent } from 'react'

import {
  ApiError,
  errorMessage,
  useCreateStore,
  useSaveExpense,
  type Expense,
  type Member,
  type Store,
} from '../api/queries'
import { centsToInput, formatCents, formatDate, parseEuro, todayIso } from '../lib/money'
import { CreatablePicker } from './CreatablePicker'
import { Modal } from './Modal'

type Defaults = { storeId: string; buyerId: string; bookingDate: string }

/**
 * Enter one receipt after the other: each saved receipt is listed as a
 * summary and a fresh form appears for the next one.
 */
export function ExpenseModal({
  members,
  stores,
  defaultBuyerId,
  onClose,
}: {
  members: Member[]
  stores: Store[]
  defaultBuyerId: string
  onClose: () => void
}) {
  const [saved, setSaved] = useState<Expense[]>([])
  const [defaults, setDefaults] = useState<Defaults>({
    storeId: '',
    buyerId: defaultBuyerId,
    bookingDate: todayIso(),
  })

  return (
    <Modal
      title="Ausgaben erfassen"
      onClose={onClose}
      footer={
        <button type="submit" className="button">
          Fertig
        </button>
      }
    >
      {saved.length > 0 && (
        <ul className="saved-receipts" aria-label="Gespeicherte Kassenzettel">
          {saved.map((e) => (
            <li key={e.id}>
              <span aria-hidden="true">✓</span> {e.store.name} · {formatCents(e.amount_cents)} ·{' '}
              {formatDate(e.booking_date)}
            </li>
          ))}
        </ul>
      )}

      {/* New key → fresh, empty form for the next receipt */}
      <ExpenseForm
        key={saved.length}
        members={members}
        stores={stores}
        defaults={defaults}
        onSaved={(e) => {
          setSaved((prev) => [...prev, e])
          // Buyer and date usually stay the same within a stack of receipts
          setDefaults({ storeId: '', buyerId: e.buyer_id, bookingDate: e.booking_date })
        }}
      />
    </Modal>
  )
}

/** Edit a single, already saved receipt. */
export function EditExpenseModal({
  expense,
  members,
  stores,
  onDelete,
  onClose,
}: {
  expense: Expense
  members: Member[]
  stores: Store[]
  /** Asks whether to delete the expense (the dialog closes) */
  onDelete: () => void
  onClose: () => void
}) {
  return (
    <Modal title="Ausgabe bearbeiten" onClose={onClose}>
      <ExpenseForm
        members={members}
        stores={stores}
        expense={expense}
        onSaved={onClose}
        onDelete={onDelete}
      />
    </Modal>
  )
}

/** Form for a new receipt (`defaults`) or for editing an existing one (`expense`). */
function ExpenseForm({
  members,
  stores,
  defaults,
  expense,
  onSaved,
  onDelete,
}: {
  members: Member[]
  stores: Store[]
  defaults?: Defaults
  expense?: Expense
  onSaved: (expense: Expense) => void
  onDelete?: () => void
}) {
  const saveExpense = useSaveExpense()
  const createStore = useCreateStore()
  // The store object itself: a store created here is not in `stores` right away
  const [store, setStore] = useState<Store | null>(
    expense?.store ?? stores.find((s) => s.id === defaults?.storeId) ?? null,
  )
  const storeId = store?.id ?? ''
  const priceRef = useRef<HTMLInputElement>(null)
  const [buyerId, setBuyerId] = useState(expense?.buyer_id ?? defaults?.buyerId ?? '')
  const [price, setPrice] = useState(expense ? centsToInput(expense.amount_cents) : '')
  const [shares, setShares] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      (expense?.shares ?? []).map((s) => [s.member_id, centsToInput(s.amount_cents)]),
    ),
  )
  const [bookingDate, setBookingDate] = useState(
    expense?.booking_date ?? defaults?.bookingDate ?? todayIso(),
  )

  const priceCents = parseEuro(price)
  const shareCents = members.map((m) => ({
    member_id: m.id,
    amount_cents: parseEuro(shares[m.id] ?? ''),
  }))
  const sharesValid = shareCents.every((s) => s.amount_cents !== null)
  const sharedCents =
    priceCents !== null && sharesValid
      ? priceCents - shareCents.reduce((sum, s) => sum + (s.amount_cents ?? 0), 0)
      : null

  const error =
    priceCents === null
      ? 'Ungültiger Preis'
      : !sharesValid
        ? 'Ungültiger Betrag bei einem Anteil'
        : sharedCents !== null && sharedCents < 0
          ? 'Persönliche Anteile übersteigen den Preis'
          : null

  const canSubmit =
    storeId !== '' &&
    buyerId !== '' &&
    bookingDate !== '' &&
    priceCents !== null &&
    priceCents > 0 &&
    error === null &&
    !saveExpense.isPending

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!canSubmit) return
    saveExpense.mutate(
      {
        id: expense?.id,
        body: {
          store_id: storeId,
          buyer_id: buyerId,
          amount_cents: priceCents,
          booking_date: bookingDate,
          shares: shareCents.flatMap((s) =>
            s.amount_cents ? [{ member_id: s.member_id, amount_cents: s.amount_cents }] : [],
          ),
        },
      },
      { onSuccess: onSaved },
    )
  }

  return (
    <form className="expense-form" onSubmit={handleSubmit} aria-label="Kassenzettel">
      <CreatablePicker
        items={stores}
        selected={store}
        onSelect={(next) => {
          setStore(next)
          // The buyer is usually right already; the price comes next
          if (next) priceRef.current?.focus()
        }}
        create={(name, done) => createStore.mutate(name, { onSuccess: done })}
        creating={createStore.isPending}
        error={
          createStore.error instanceof ApiError && createStore.error.status === 409
            ? 'Dieses Geschäft gibt es schon.'
            : createStore.isError
              ? errorMessage(createStore.error, 'Geschäft konnte nicht angelegt werden.')
              : null
        }
        onTyping={() => createStore.reset()}
        label="Geschäft"
        showLabel
        placeholder="z. B. Rewe – neue werden angelegt"
        autoFocus={!expense}
      />

      <label>
        Käufer
        <select value={buyerId} onChange={(e) => setBuyerId(e.target.value)} required>
          {members.map((m) => (
            <option key={m.id} value={m.id}>
              {m.display_name}
            </option>
          ))}
        </select>
      </label>

      <label>
        Preis (€)
        <input
          ref={priceRef}
          inputMode="decimal"
          value={price}
          onChange={(e) => setPrice(e.target.value)}
          placeholder="0,00"
          required
        />
      </label>

      <label>
        Buchungsdatum
        <input
          type="date"
          value={bookingDate}
          onChange={(e) => setBookingDate(e.target.value)}
          required
        />
      </label>

      <fieldset className="shares">
        <legend>Persönliche Anteile</legend>
        {members.map((m) => (
          <label key={m.id}>
            {m.display_name} (€)
            <input
              inputMode="decimal"
              value={shares[m.id] ?? ''}
              onChange={(e) => setShares((prev) => ({ ...prev, [m.id]: e.target.value }))}
              placeholder="0,00"
            />
          </label>
        ))}
        <div className="computed">
          <span>Geteilt</span>
          <output aria-live="polite">
            {sharedCents !== null && sharedCents >= 0 && priceCents ? (
              <>
                {formatCents(sharedCents)}
                {members.length > 1 && (
                  <small> (je {formatCents(sharedCents / members.length)})</small>
                )}
              </>
            ) : (
              '–'
            )}
          </output>
        </div>
      </fieldset>

      {error && (price !== '' || !sharesValid) && (
        <p role="alert" className="form-error">
          {error}
        </p>
      )}
      {saveExpense.isError && (
        <p role="alert" className="form-error">
          {errorMessage(saveExpense.error, 'Speichern fehlgeschlagen.')}
        </p>
      )}

      <div className="form-actions">
        {onDelete && (
          <button type="button" className="button danger entry-delete" onClick={onDelete}>
            Löschen
          </button>
        )}
        <button type="submit" className="button primary" disabled={!canSubmit}>
          {saveExpense.isPending
            ? 'Speichert …'
            : expense
              ? 'Speichern'
              : 'Speichern & nächster Zettel'}
        </button>
      </div>
    </form>
  )
}
