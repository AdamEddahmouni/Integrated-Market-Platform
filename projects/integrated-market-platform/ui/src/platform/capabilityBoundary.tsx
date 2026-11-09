import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = { label: string; resetKey?: string; children: ReactNode };
type State = { error: Error | null };

/** Keeps a capability-panel failure inside the panel. The screener grid stays mounted. */
export class CapabilityErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidUpdate(previous: Props) {
    if (this.state.error && previous.resetKey !== this.props.resetKey) this.setState({ error: null });
  }

  componentDidCatch(_error: Error, _info: ErrorInfo) {}

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <p role="alert">
        {this.props.label} failed to render.{" "}
        <button type="button" onClick={() => this.setState({ error: null })}>Retry</button>
      </p>
    );
  }
}
