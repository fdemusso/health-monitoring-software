import { Component, type ErrorInfo, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'

/** A render error is retried this many times in a row (the tree is mounted again) before the fallback screen asks the user. */
const AUTO_RETRIES = 2
/** A tree that stays up this long counts as recovered: the next error starts the retries over. */
const STABLE_MS = 10_000

interface State { error: Error | null; retrying: boolean }

/**
 * Without a boundary an error thrown while rendering unmounts the whole app and leaves a white page that only a reload cures.
 * Here the tree is mounted again (a render error is often transient, e.g. a frame that arrives half-formed after a reconnect);
 * if it keeps failing, a screen with a retry and a reload button replaces the white page.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null, retrying: false }
  private failedAt = 0
  private attempts = 0
  private timer: ReturnType<typeof setTimeout> | null = null

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('UI render error', error, info.componentStack)
    const now = Date.now()
    if (now - this.failedAt > STABLE_MS) this.attempts = 0
    this.failedAt = now
    if (this.attempts++ < AUTO_RETRIES) {
      this.setState({ retrying: true })
      this.timer = setTimeout(() => this.setState({ error: null, retrying: false }), 500)
    }
  }

  componentWillUnmount(): void {
    if (this.timer) clearTimeout(this.timer)
  }

  render() {
    const { error, retrying } = this.state
    if (!error) return this.props.children
    if (retrying) return null
    return (
      <div role="alert" className="fixed inset-0 z-[100] flex flex-col items-center justify-center gap-6 bg-background px-10 text-center">
        <h1 className="text-3xl">Something went wrong</h1>
        <p className="max-w-md text-base text-muted-foreground">The display stopped. The simulation keeps running on the server: nothing is lost.</p>
        <div className="flex gap-3">
          <Button onClick={() => { this.attempts = 0; this.setState({ error: null }) }}>Try again</Button>
          <Button variant="outline" onClick={() => window.location.reload()}>Reload the page</Button>
        </div>
      </div>
    )
  }
}
