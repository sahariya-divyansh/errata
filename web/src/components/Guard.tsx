"use client";

import { Component, type ReactNode } from "react";

/** Shows `instead` when the 3D view cannot start, for example without WebGL. */
export class Guard extends Component<{ children: ReactNode; instead: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    return this.state.failed ? this.props.instead : this.props.children;
  }
}
