import { useState, type FormEvent } from 'react'
import { LockKeyhole } from 'lucide-react'
import { signIn } from '../api'
import { Button } from '../shared/Button'

export const Login = ({ onLogin }: { onLogin: () => void }) => {
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    e.currentTarget.reset()
    setPending(true)
    try {
      await signIn(String(data.get('user')), String(data.get('password')))
      onLogin()
    } catch (err) {
      setError(
        err instanceof Error && err.name === 'Error'
          ? err.message
          : 'Unable to sign in. Check the API and your credentials.',
      )
    } finally {
      setPending(false)
    }
  }
  return (
    <main className="mx-auto max-w-md px-5 py-16">
      <form onSubmit={submit} autoComplete="off" className="panel grid gap-5">
        <LockKeyhole size={32} />
        <h1 className="text-3xl tracking-tight font-semibold">Admin sign in</h1>
        <label>
          Username
          <input className="field" name="user" required autoComplete="off" />
        </label>
        <label>
          Password
          <input
            className="field"
            name="password"
            type="password"
            minLength={6}
            placeholder="At least 6 characters"
            required
            autoComplete="off"
          />
        </label>
        {error && (
          <p role="alert" className="text-red-800">
            {error}
          </p>
        )}
        <Button disabled={pending}>
          {pending ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>
    </main>
  )
}
