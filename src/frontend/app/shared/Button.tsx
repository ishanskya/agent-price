import type { ButtonHTMLAttributes } from 'react'
export const Button = (props: ButtonHTMLAttributes<HTMLButtonElement>) => (
  <button
    {...props}
    className="flex justify-center items-center gap-2 rounded-xl bg-[#c1ef84] px-4 py-3 font-semibold text-[#12372c] hover:bg-[#ade466] w-full"
  />
)
