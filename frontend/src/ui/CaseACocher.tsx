import { forwardRef, type InputHTMLAttributes, type ReactNode, useId } from 'react'

interface Props extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  children: ReactNode
  erreur?: string
}

/** Case à cocher de la charte (E02) : 22 px, menthe une fois cochée, zone tactile ≥ 48 px. */
export const CaseACocher = forwardRef<HTMLInputElement, Props>(function CaseACocher({ children, erreur, id, ...props }, ref) {
  const autoId = useId()
  const caseId = id ?? autoId
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={caseId} className="flex min-h-12 cursor-pointer items-center gap-3 text-libelle font-medium text-label">
        <span className="relative flex size-12 shrink-0 items-center justify-center -m-[13px]">
          <input
            ref={ref}
            id={caseId}
            type="checkbox"
            aria-invalid={erreur ? true : undefined}
            aria-describedby={erreur ? `${caseId}-erreur` : undefined}
            className="peer size-[22px] cursor-pointer appearance-none rounded-[6px] border-[1.5px] border-border-control bg-surface checked:border-primary checked:bg-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus"
            {...props}
          />
          <svg aria-hidden="true" viewBox="0 0 12 9" className="pointer-events-none absolute hidden w-3 peer-checked:block">
            <path d="M1 4.5 4.5 8 11 1" fill="none" stroke="#17243A" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
        <span>{children}</span>
      </label>
      {erreur && (
        <p id={`${caseId}-erreur`} className="text-libelle font-semibold text-error">
          {erreur}
        </p>
      )}
    </div>
  )
})
