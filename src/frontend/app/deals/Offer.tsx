import { ExternalLink } from 'lucide-react'
import type { Deal } from './api'

export const Offer = ({ deal }: { deal: Deal }) => (
  <article className="min-w-0 break-words">
    <div className="flex items-center flex-wrap gap-3 justify-between">
      <span className="badge">{deal.category}</span>
      <strong className="text-xl tracking-tight">
        {(deal.cents / 100).toLocaleString('en-US', {
          style: 'currency',
          currency: 'USD',
        })}
      </strong>
    </div>
    <h3 className="font-semibold mt-3">{deal.title}</h3>
    {deal.title !== deal.description && (
      <p className="text-sm mt-2 leading-6 text-[#50645b]">
        {deal.description}
      </p>
    )}
    <a
      className="inline-flex items-center gap-1 text-sm mt-3 underline font-semibold"
      href={deal.url}
      target="_blank"
      rel="noopener noreferrer"
    >
      View original offer <ExternalLink size={14} />
    </a>
  </article>
)
