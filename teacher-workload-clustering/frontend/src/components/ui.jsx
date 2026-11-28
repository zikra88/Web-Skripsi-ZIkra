/**
 * Design System Components
 * Button, Input, Card, Badge, Alert, Modal, Spinner, Dropdown
 */
import React, { forwardRef, useEffect, useRef } from 'react'
import { clsx } from 'clsx'
import { X, AlertCircle, CheckCircle, Info, AlertTriangle } from 'lucide-react'

// ─────────────────────────── Button ────────────────────────────

const buttonVariants = {
  primary: 'bg-primary text-white hover:bg-primary-dark focus-visible:ring-primary',
  secondary: 'bg-secondary/20 text-primary-dark hover:bg-secondary/40 focus-visible:ring-secondary',
  outline: 'border border-border text-primary-dark hover:bg-surface focus-visible:ring-primary',
  ghost: 'text-primary-dark hover:bg-surface focus-visible:ring-primary',
  danger: 'bg-red-600 text-white hover:bg-red-700 focus-visible:ring-red-500',
}

const buttonSizes = {
  sm: 'h-8  px-3 text-xs',
  md: 'h-10 px-4 text-sm',
  lg: 'h-11 px-6 text-base',
  icon: 'h-9  w-9  text-sm p-0',
}

export const Button = forwardRef(function Button(
  { variant = 'primary', size = 'md', disabled, loading, className, children, ...props },
  ref
) {
  return (
    <button
      ref={ref}
      disabled={disabled || loading}
      className={clsx(
        'inline-flex items-center justify-center gap-2 rounded-lg font-medium',
        'transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-1',
        'disabled:opacity-50 disabled:pointer-events-none',
        buttonVariants[variant],
        buttonSizes[size],
        className
      )}
      {...props}
    >
      {loading && <Spinner size="sm" className="text-current" />}
      {children}
    </button>
  )
})

// ─────────────────────────── Input ────────────────────────────

export const Input = forwardRef(function Input(
  { label, error, hint, className, ...props },
  ref
) {
  return (
    <div className="flex flex-col gap-1">
      {label && (
        <label className="text-sm font-medium text-primary-dark">{label}</label>
      )}
      <input
        ref={ref}
        className={clsx(
          'h-10 w-full rounded-lg border bg-white px-3 text-sm text-primary-dark placeholder:text-border',
          'transition-colors focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary',
          error ? 'border-red-400' : 'border-border',
          className
        )}
        {...props}
      />
      {error && <span className="text-xs text-red-500">{error}</span>}
      {hint && !error && <span className="text-xs text-secondary">{hint}</span>}
    </div>
  )
})

// ─────────────────────────── Card ────────────────────────────

export function Card({ className, children, ...props }) {
  return (
    <div
      className={clsx(
        'rounded-xl border border-border bg-white shadow-card',
        className
      )}
      {...props}
    >
      {children}
    </div>
  )
}

export function CardHeader({ className, children }) {
  return (
    <div className={clsx('flex items-center justify-between px-6 py-4 border-b border-border', className)}>
      {children}
    </div>
  )
}

export function CardContent({ className, children }) {
  return <div className={clsx('p-6', className)}>{children}</div>
}

// ─────────────────────────── Badge ────────────────────────────

const badgeVariants = {
  default: 'bg-secondary/20 text-primary-dark',
  success: 'bg-green-100 text-green-800',
  warning: 'bg-accent/40 text-yellow-800',
  danger: 'bg-red-100 text-red-700',
  info: 'bg-blue-100 text-blue-700',
  admin: 'bg-primary/15 text-primary-dark',
  user: 'bg-secondary/25 text-primary-dark',
}

export function Badge({ variant = 'default', className, children }) {
  return (
    <span
      className={clsx(
        'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium',
        badgeVariants[variant],
        className
      )}
    >
      {children}
    </span>
  )
}

// ─────────────────────────── Alert ────────────────────────────

const alertConfig = {
  info: { icon: Info, cls: 'bg-blue-50  border-blue-200  text-blue-800' },
  success: { icon: CheckCircle, cls: 'bg-green-50 border-green-200 text-green-800' },
  warning: { icon: AlertTriangle, cls: 'bg-yellow-50 border-yellow-200 text-yellow-800' },
  error: { icon: AlertCircle, cls: 'bg-red-50   border-red-200   text-red-700' },
}

export function Alert({ type = 'info', title, children, onClose }) {
  const { icon: Icon, cls } = alertConfig[type] ?? alertConfig.info
  return (
    <div className={clsx('flex gap-3 rounded-lg border p-4', cls)}>
      <Icon className="h-5 w-5 mt-0.5 flex-shrink-0" />
      <div className="flex-1 text-sm">
        {title && <p className="font-semibold mb-1">{title}</p>}
        {children}
      </div>
      {onClose && (
        <button onClick={onClose} className="flex-shrink-0 opacity-70 hover:opacity-100">
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  )
}

// ─────────────────────────── Spinner ────────────────────────────

const spinnerSizes = { sm: 'h-4 w-4', md: 'h-6 w-6', lg: 'h-8 w-8' }

export function Spinner({ size = 'md', className }) {
  return (
    <svg
      className={clsx('animate-spin text-primary', spinnerSizes[size], className)}
      xmlns="http://www.w3.org/2000/svg"
      fill="none"
      viewBox="0 0 24 24"
    >
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path
        className="opacity-75"
        fill="currentColor"
        d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
      />
    </svg>
  )
}

// ─────────────────────────── Modal ────────────────────────────

export function Modal({ open, onClose, title, children, maxWidth = 'max-w-lg' }) {
  const overlayRef = useRef(null)

  // Close on Escape
  useEffect(() => {
    if (!open) return
    const handler = (e) => { if (e.key === 'Escape') onClose?.() }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, onClose])

  if (!open) return null

  return (
    <div
      ref={overlayRef}
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40"
      onClick={(e) => { if (e.target === overlayRef.current) onClose?.() }}
    >
      <div className={clsx('w-full rounded-xl bg-white shadow-xl', maxWidth)}>
        {title && (
          <div className="flex items-center justify-between border-b border-border px-6 py-4">
            <h3 className="text-base font-semibold text-primary-dark">{title}</h3>
            <button
              onClick={onClose}
              className="rounded-lg p-1 text-secondary hover:bg-surface hover:text-primary-dark"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        )}
        <div className="p-6">{children}</div>
      </div>
    </div>
  )
}

// ─────────────────────────── Table ────────────────────────────

export function Table({ children, className }) {
  return (
    <div className="w-full overflow-x-auto rounded-lg border border-border">
      <table className={clsx('w-full text-sm border-collapse', className)}>
        {children}
      </table>
    </div>
  )
}

export function Th({ children, className }) {
  return (
    <th
      className={clsx(
        'px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-secondary bg-surface border-b border-border',
        className
      )}
    >
      {children}
    </th>
  )
}

export function Td({ children, className }) {
  return (
    <td className={clsx('px-4 py-3 border-b border-border/60 text-primary-dark', className)}>
      {children}
    </td>
  )
}

// ─────────────────────────── Dropdown / Select ───────────────

export const Select = forwardRef(function Select(
  { label, error, className, children, ...props },
  ref
) {
  return (
    <div className="flex flex-col gap-1">
      {label && (
        <label className="text-sm font-medium text-primary-dark">{label}</label>
      )}
      <select
        ref={ref}
        className={clsx(
          'h-10 w-full rounded-lg border bg-white px-3 text-sm text-primary-dark',
          'transition-colors focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary',
          error ? 'border-red-400' : 'border-border',
          className
        )}
        {...props}
      >
        {children}
      </select>
      {error && <span className="text-xs text-red-500">{error}</span>}
    </div>
  )
})

// ─────────────────────────── Loading Page ──────────────────────

export function PageLoader() {
  return (
    <div className="flex h-screen items-center justify-center bg-surface">
      <Spinner size="lg" />
    </div>
  )
}
