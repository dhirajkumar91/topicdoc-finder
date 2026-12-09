import React from 'react'

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null }
  }
  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }
  componentDidCatch(error) {
    console.error('Render error:', error)
  }
  reset = () => this.setState({ hasError: false, error: null })
  render() {
    if (this.state.hasError) {
      return (
        <div className="p-6 rounded-xl border border-red-200 bg-red-50 text-red-700">
          <p className="font-semibold mb-2">Something went wrong rendering results.</p>
          <p className="text-xs mb-3">{String(this.state.error?.message || this.state.error)}</p>
          <button onClick={this.reset} className="px-3 py-1.5 text-xs font-medium bg-white border border-red-200 rounded hover:bg-red-100">
            Retry
          </button>
        </div>
      )
    }
    return this.props.children
  }
}
