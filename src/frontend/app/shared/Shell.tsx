import { Layers } from 'lucide-react'
import type { ReactNode } from 'react'
import { useStatusQuery } from '../api'

export const Shell = ({
  admin,
  children,
}: {
  admin: boolean
  children: ReactNode
}) => {
  const { data } = useStatusQuery()
  return (
    <>
      <header className="border-b border-black/10 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-5 py-4">
          <a
            href="#pricing"
            className="flex gap-2 font-bold text-lg items-center"
          >
            <Layers />
            CapStone
          </a>
          <nav className="flex gap-1 text-sm font-semibold">
            {['Pricing', 'Admin'].map((label, i) => (
              <a
                key={label}
                href={'#' + label.toLowerCase()}
                aria-current={Boolean(i) === admin ? 'page' : undefined}
                className="rounded-full px-3 py-2 aria-[current]:bg-[#e6eadf] hover:underline"
              >
                {label}
              </a>
            ))}
          </nav>
          {!admin && (
            <span className="hidden sm:block text-sm">
              {data?.mode === 'modal'
                ? 'Specialist · Live'
                : data
                  ? 'Specialist · Demo'
                  : 'Connecting…'}
            </span>
          )}
        </div>
      </header>
      {children}
    </>
  )
}
