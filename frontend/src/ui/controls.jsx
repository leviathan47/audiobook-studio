import { useEffect, useId, useRef } from 'react'
import { Close } from './icons'

export function Field({ label, hint, children }) {
  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children(id)}
      {hint && <p className="hint">{hint}</p>}
    </div>
  )
}

export function Text({ label, hint, value, onChange, multiline, rows = 4, ...rest }) {
  const Tag = multiline ? 'textarea' : 'input'
  return (
    <Field label={label} hint={hint}>
      {(id) => (
        <Tag
          id={id}
          className="input"
          value={value}
          rows={multiline ? rows : undefined}
          onChange={(e) => onChange(e.target.value)}
          {...rest}
        />
      )}
    </Field>
  )
}

export function Slider({ label, hint, value, onChange, min, max, step = 1, show = String, disabled }) {
  return (
    <Field label={label} hint={hint}>
      {(id) => (
        <div className="slider">
          <input
            id={id}
            type="range"
            min={min}
            max={max}
            step={step}
            value={value}
            disabled={disabled}
            onChange={(e) => onChange(Number(e.target.value))}
          />
          <output htmlFor={id}>{show(value)}</output>
        </div>
      )}
    </Field>
  )
}

export function Check({ label, hint, checked, onChange }) {
  return (
    <label className="check">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>
        {label}
        {hint && <small>{hint}</small>}
      </span>
    </label>
  )
}

export function Choice({ legend, name, value, options, onChange }) {
  return (
    <fieldset className="choice">
      <legend>{legend}</legend>
      {options.map((option) => (
        <label key={option.value} className="check">
          <input
            type="radio"
            name={name}
            checked={value === option.value}
            onChange={() => onChange(option.value)}
          />
          <span>
            {option.label}
            {option.hint && <small>{option.hint}</small>}
          </span>
        </label>
      ))}
    </fieldset>
  )
}

export function Dialog({ title, onClose, children, wide }) {
  const ref = useRef(null)
  useEffect(() => {
    const dialog = ref.current
    if (!dialog.open) dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      ref={ref}
      className={`dialog ${wide ? 'dialog-wide' : ''}`}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onMouseDown={(e) => e.target === ref.current && onClose()}
    >
      <div className="dialog-body">
        <header>
          <h2>{title}</h2>
          <button className="icon-button" aria-label="Close" onClick={onClose}>
            <Close size={20} />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  )
}

export function Meter({ value, label }) {
  const percent = Math.round(value * 100)
  return (
    <div className="meter" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
      <span style={{ width: `${percent}%` }} />
    </div>
  )
}

export function FileButton({ accept, onFile, children, className = 'button', disabled }) {
  const input = useRef(null)
  return (
    <>
      <input
        ref={input}
        type="file"
        hidden
        accept={accept}
        onChange={(e) => {
          const file = e.target.files?.[0]
          e.target.value = ''
          if (file) onFile(file)
        }}
      />
      <button type="button" className={className} disabled={disabled} onClick={() => input.current.click()}>
        {children}
      </button>
    </>
  )
}
