import { useId, useRef, useState, type FormEvent } from 'react'
import { FiCheck } from 'react-icons/fi'

import { ApiError, errorMessage } from '../../api/core'
import { useCreateStore, useSaveExpense, type Expense, type Store } from '../../api/expenses'
import { type Member } from '../../api/household'
import {
  centsToInput,
  formatCents,
  formatDate,
  isEuroSum,
  parseEuroSum,
  todayIso,
} from '../../lib/money'
import { CreatablePicker } from '../ui/CreatablePicker'
import { Modal, ModalActions, useModalClose } from '../ui/Modal'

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
    <Modal title="Ausgaben erfassen" onClose={onClose}>
      {saved.length > 0 && (
        <ul className="saved-receipts" aria-label="Gespeicherte Kassenzettel">
          {saved.map((e) => (
            <li key={e.id}>
              <FiCheck aria-hidden="true" /> {e.store.name} · {formatCents(e.amount_cents)} ·{' '}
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
  onClose,
}: {
  expense: Expense
  members: Member[]
  stores: Store[]
  onClose: () => void
}) {
  return (
    <Modal title="Ausgabe bearbeiten" onClose={onClose}>
      <ExpenseForm members={members} stores={stores} expense={expense} onSaved={onClose} />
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
}: {
  members: Member[]
  stores: Store[]
  defaults?: Defaults
  expense?: Expense
  onSaved: (expense: Expense) => void
}) {
  const formId = useId()
  const close = useModalClose()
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

  // Like the shares, the price may be a calculation such as "4+8". It is zero or
  // negative when returned deposit covers or exceeds the purchase.
  const priceCents = parseEuroSum(price, { allowNegative: true })
  const shareCents = members.map((m) => ({
    member_id: m.id,
    // Shares may be calculations such as "4+8" (several items on the receipt)
    amount_cents: parseEuroSum(shares[m.id] ?? ''),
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
        : null

  const canSubmit =
    storeId !== '' &&
    buyerId !== '' &&
    bookingDate !== '' &&
    price.trim() !== '' &&
    priceCents !== null &&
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

  // `form` ties the button to this form: ModalActions renders it in the modal footer
  const saveButton = (
    <button type="submit" form={formId} className="button button-primary" disabled={!canSubmit}>
      {saveExpense.isPending
        ? 'Speichert …'
        : expense
          ? 'Speichern'
          : 'Speichern & nächster Zettel'}
    </button>
  )

  return (
    <form
      id={formId}
      className="form-stack expense-form"
      onSubmit={handleSubmit}
      aria-label="Kassenzettel"
    >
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

      <label className="field">
        <span className="label">Käufer</span>
        <select
          className="select"
          value={buyerId}
          onChange={(e) => setBuyerId(e.target.value)}
          required
        >
          {members.map((m) => (
            <option key={m.id} value={m.id}>
              {m.display_name}
            </option>
          ))}
        </select>
      </label>

      <label className="field">
        <span className="label">Preis (€)</span>
        <input
          className="input"
          ref={priceRef}
          // Text keyboard: the decimal pad on phones has no "+"
          inputMode="text"
          autoComplete="off"
          value={price}
          onChange={(e) => setPrice(e.target.value)}
          onBlur={(e) => {
            // Replace a calculation with its result once the field is left
            const cents = parseEuroSum(e.target.value, { allowNegative: true })
            if (isEuroSum(e.target.value) && cents !== null) setPrice(centsToInput(cents))
          }}
          placeholder="0,00 oder 4+8"
          required
        />
      </label>

      <label className="field">
        <span className="label">Buchungsdatum</span>
        <input
          className="input"
          type="date"
          value={bookingDate}
          onChange={(e) => setBookingDate(e.target.value)}
          required
        />
      </label>

      <fieldset className="shares">
        <legend>Persönliche Anteile</legend>
        {members.map((m) => (
          <label key={m.id} className="field">
            <span className="label">{m.display_name} (€)</span>
            <input
              className="input"
              // Text keyboard: the decimal pad on phones has no "+"
              inputMode="text"
              autoComplete="off"
              value={shares[m.id] ?? ''}
              onChange={(e) => setShares((prev) => ({ ...prev, [m.id]: e.target.value }))}
              onBlur={(e) => {
                // Replace a calculation with its result once the field is left
                const cents = parseEuroSum(e.target.value)
                if (isEuroSum(e.target.value) && cents !== null) {
                  setShares((prev) => ({ ...prev, [m.id]: centsToInput(cents) }))
                }
              }}
              placeholder="0,00 oder 4+8"
            />
          </label>
        ))}
        <div className="computed">
          <span>Geteilt</span>
          <output aria-live="polite">
            {/* Negative when the shares exceed the price, e.g. after a deposit refund:
                everyone is credited an equal part */}
            {sharedCents !== null && price.trim() !== '' ? (
              <>
                {formatCents(sharedCents)}
                {members.length > 1 && (
                  <small> (je {formatCents(sharedCents / members.length)})</small>
                )}
                {sharedCents < 0 && <small className="muted"> Gutschrift, z. B. Pfand</small>}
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

      <ModalActions>
        {close && (
          <button type="button" className="button" onClick={close}>
            {expense ? 'Abbrechen' : 'Schließen'}
          </button>
        )}
        {saveButton}
      </ModalActions>
    </form>
  )
}
